"""Deterministic queries shared by charts and agent."""
import inspect
from difflib import get_close_matches
from typing import Any

import pandas as pd

from config import DEFAULT_START, FIRST_YEAR, PROVINCE, SOURCE
from data import Population


def number(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def percent(value: float) -> str:
    return f"{value:+.2f}%".replace(".", ",")


class QueryError(ValueError):
    pass


def resolve(data: Population, region: str) -> str:
    if not isinstance(region, str):
        raise QueryError("Geef een geldige regionaam op.")
    key = " ".join(region.casefold().replace("’", "'").split())
    aliases = {"den bosch": "'s-Hertogenbosch", "nuenen": "Nuenen, Gerwen en Nederwetten"}
    names = {name.casefold(): name for name in data.counts.columns}
    name = names.get(aliases.get(key, key).casefold())
    if not name:
        suggestions = get_close_matches(key, names, n=1, cutoff=0.8)
        hint = (f"Bedoel je {names[suggestions[0]]}?" if suggestions else
                "Welke huidige gemeente in Noord-Brabant bedoel je?")
        raise QueryError(f"Ik vind ‘{region.strip()}’ niet in de Brabantse gemeentelijst. {hint}")
    return name


def period(data: Population, start: int | None, end: int | None, compare: bool) -> dict:
    for year in (start, end):
        if year is not None and (type(year) is not int or year not in data.counts.index):
            raise QueryError(f"Kies een beschikbaar jaar van {FIRST_YEAR} t/m {data.latest}.")
    if start is None and end is None and compare:
        start = DEFAULT_START
    if start is None:
        start = end if end is not None else data.latest
    if end is None:
        end = data.latest
    if start > end:
        raise QueryError("Het beginjaar moet vóór of gelijk aan het eindjaar zijn.")
    return dict(start_year=start, end_year=end, source=SOURCE, reference="1 januari")


def observation(data: Population, name: str, start_year: int, end_year: int) -> dict:
    first = data.counts.at[start_year, name]
    last = data.counts.at[end_year, name]
    result = dict(region=name, start=None if pd.isna(first) else int(first),
                  population=None if pd.isna(last) else int(last))
    reason = data.reason(name, start_year, end_year)
    if reason:
        return dict(**result, error=reason)
    if start_year == end_year:
        return result
    delta = int(last) - int(first)
    return dict(**result, change=delta, percent=100 * delta / int(first) if first else None,
                decline=delta < 0)


def get_population(data: Population, region: str, start_year: int | None = None,
                   end_year: int | None = None) -> dict:
    info = period(data, start_year, end_year, False)
    name = resolve(data, region)
    start, end = info["start_year"], info["end_year"]
    result = {**info, **observation(data, name, start, end)}
    if start < end:
        result["annual"] = {
            int(year): None if pd.isna(value) else int(value)
            for year, value in data.counts.loc[start:end, name].items()
        }
    return result


def compare_population(data: Population, regions: list[str], start_year: int | None = None,
                       end_year: int | None = None) -> dict:
    if not isinstance(regions, list) or not 1 <= len(regions) <= len(data.municipalities):
        raise QueryError("Geef een lijst met gemeenten op.")
    names = data.municipalities if regions == ["all"] else [resolve(data, r) for r in regions]
    if PROVINCE in names or len(set(names)) != len(names):
        raise QueryError("Kies verschillende gemeenten in Noord-Brabant.")
    info = period(data, start_year, end_year, True)
    rows, excluded = [], []
    for name in names:
        row = observation(data, name, info["start_year"], info["end_year"])
        if "error" in row:
            excluded.append(row)
        else:
            rows.append(row)
    if info["start_year"] == info["end_year"]:
        rows.sort(key=lambda row: -row["population"])
    else:
        rows.sort(key=lambda row: -row["percent"] if row["percent"] is not None else float("inf"))
    return dict(**info, rows=rows, excluded=excluded)


REGISTRY = {"get_population": get_population, "compare_population": compare_population}


def dispatch(data: Population, name: str, arguments: dict[str, Any]) -> dict:
    if not isinstance(name, str) or name not in REGISTRY or not isinstance(arguments, dict):
        raise QueryError("Onbekend hulpmiddel of ongeldige invoer.")
    function = REGISTRY[name]
    try:
        inspect.signature(function).bind(data, **arguments)
    except TypeError as exc:
        raise QueryError("Ongeldige parameters. Vermeld een regio en eventueel een jaar.") from exc
    return function(data, **arguments)
