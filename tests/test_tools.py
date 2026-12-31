import pytest

from tools import compare_population, dispatch, get_population, QueryError


def test_lookup(sample):
    assert get_population(sample, " a ")["population"] == 150
    assert get_population(sample, "A", 2022, 2022)["population"] == 100
    assert get_population(sample, "C", 2022, 2022)["population"] is None
    assert get_population(sample, "D", 2023)["change"] == 10


def test_rank_and_exclusions(sample):
    result = compare_population(sample, ["all"])
    first, second, zero = result["rows"]
    assert first["region"] == "A" and first["percent"] == 50
    assert second["change"] == -20 and second["percent"] == -10 and second["decline"]
    assert zero["percent"] is None
    assert {r["region"] for r in result["excluded"]} == {"C", "D"}


@pytest.mark.parametrize("args", [
    {}, {"region": "Amsterdam"}, {"region": "A", "end_year": 2050},
    {"region": "A", "start_year": 2024, "end_year": 2022},
    {"region": "A", "start_year": True}, {"region": "B", "extra": 1},
    {"region": "B", "start_year": "2022"},
])
def test_bad_arguments(sample, args):
    with pytest.raises(QueryError):
        dispatch(sample, "get_population", args)


@pytest.mark.parametrize("regions", [[], "all", ["A", "a"], ["all", "A"], [None]])
def test_bad_comparisons(sample, regions):
    with pytest.raises(QueryError):
        dispatch(sample, "compare_population", {"regions": regions})
