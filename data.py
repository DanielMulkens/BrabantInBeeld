"""Load January population counts for the 2026 municipal geography."""
import re
from dataclasses import dataclass
from datetime import datetime

import pandas as pd
import requests

from config import FIRST_YEAR, MAP_YEAR, PROVINCE

BASE = "https://opendata.cbs.nl/ODataApi/OData/"


class DataError(Exception):
    pass


def fetch(session: requests.Session, path: str, **params: str) -> list[dict]:
    url = BASE + path
    rows = []
    visited = set()
    while url:
        if not url.startswith(BASE) or url in visited:
            raise DataError("Ongeldige vervolgpagina van CBS.")
        visited.add(url)
        response = session.get(url, params=params, timeout=(5, 25))
        response.raise_for_status()
        page = response.json()
        rows.extend(page["value"])
        url = page.get("odata.nextLink")
        params = {}
    return rows


@dataclass
class Population:
    counts: pd.DataFrame  # year x region, nullable integers
    changes: dict[str, set[int]]

    @property
    def latest(self) -> int:
        return int(self.counts.index.max())

    @property
    def municipalities(self) -> list[str]:
        return sorted(self.counts.columns.drop(PROVINCE))

    def reason(self, name: str, start: int, end: int) -> str | None:
        if any(start < year <= end for year in self.changes.get(name, set())):
            return "Gemeentelijke herindeling binnen de periode."
        if self.counts.loc[start:end, name].isna().any():
            return "Inwonertal ontbreekt voor een of meer peildata."
        return None


def normalize(rows: list[dict], names: dict[str, str], years: list[int]) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    frame["region"] = frame.RegioS.str.strip().map(names)
    frame["year"] = frame.Perioden.str.extract(r"^(\d{4})JJ00$", expand=False).astype(int)
    values = pd.to_numeric(frame.TotaleBevolking_1, errors="raise")
    if (values.dropna() < 0).any() or frame.region.isna().any():
        raise DataError("Onverwachte regio of negatief inwonertal bij CBS.")
    frame["population"] = values.astype("Int64")
    counts = frame.pivot(index="year", columns="region", values="population")
    counts = counts.reindex(index=years, columns=list(names.values()))
    latest = counts[PROVINCE].last_valid_index()
    if latest is None:
        raise DataError("CBS levert geen provinciecijfers.")
    return counts.loc[:latest]


def load_population() -> Population:
    try:
        with requests.Session() as session:
            # The geographic table uses padded codes. Filter locally after projection.
            geography = fetch(session, "86247NED/TypedDataSet", **{"$select": "RegioS,Naam_2,Code_28"})
            names = {row["RegioS"].strip(): row["Naam_2"].strip()
                     for row in geography if row["Code_28"].strip() == "PV30"}
            if len(names) != 56 or len(set(names.values())) != len(names):
                raise DataError("De gemeentelijst voor 2026 is onvolledig.")
            names["PV30"] = PROVINCE
            metadata = fetch(session, "70072ned/RegioS")
            changes = {}
            for row in metadata:
                code = row["Key"].strip()
                if code in names:
                    dates = re.findall(r"herindeling per (\d\d-\d\d-\d{4})", row["Description"] or "")
                    # A change after January affects the following January observation.
                    changes[names[code]] = {
                        datetime.strptime(date, "%d-%m-%Y").year + int(not date.startswith("01-01"))
                        for date in dates
                    }
            if set(changes) != set(names.values()):
                raise DataError("CBS mist regiometadata.")
            periods = fetch(session, "70072ned/Perioden")
            years = list(range(FIRST_YEAR, MAP_YEAR + 1))
            if not {f"{year}JJ00" for year in years} <= {p["Key"] for p in periods}:
                raise DataError("CBS mist een jaar in de gekozen periode.")
            rows = []
            codes = list(names)
            for offset in range(0, len(codes), 12):
                regions = " or ".join(f"RegioS eq '{code.ljust(6)}'" for code in codes[offset:offset+12])
                rows.extend(fetch(session, "70072ned/TypedDataSet", **{
                    "$select": "RegioS,Perioden,TotaleBevolking_1",
                    "$filter": f"({regions}) and Perioden ge '{FIRST_YEAR}JJ00' and Perioden le '{MAP_YEAR}JJ00'",
                }))
            counts = normalize(rows, names, years)
            if counts.empty or counts[PROVINCE].isna().any():
                raise DataError("De provinciale tijdreeks is onvolledig.")
            for year, row in counts.dropna().iterrows():
                if row.drop(PROVINCE).sum() != row[PROVINCE]:
                    raise DataError(f"Gemeenten en provincietotaal wijken af in {year}.")
            return Population(counts, changes)
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise DataError("CBS is onbereikbaar of levert onverwachte gegevens. Probeer het opnieuw.") from exc
