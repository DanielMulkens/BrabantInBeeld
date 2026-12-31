import pandas as pd
import pytest

from data import normalize, fetch
from unittest.mock import Mock


def test_padded_code_and_null():
    rows = [{"RegioS": "PV30  ", "Perioden": "2022JJ00", "TotaleBevolking_1": 10.0}]
    frame = normalize(rows, {"PV30": "Noord-Brabant", "GM1234": "A"}, [2022])
    assert frame.at[2022, "Noord-Brabant"] == 10
    assert pd.isna(frame.at[2022, "A"])
    with pytest.raises(ValueError):
        normalize(rows * 2, {"PV30": "Noord-Brabant"}, [2022])


def test_pagination():
    session = Mock()
    session.get.return_value.json.side_effect = [
        {"value": [1], "odata.nextLink": "https://opendata.cbs.nl/ODataApi/OData/next"},
        {"value": [2]},
    ]
    assert fetch(session, "example") == [1, 2]
