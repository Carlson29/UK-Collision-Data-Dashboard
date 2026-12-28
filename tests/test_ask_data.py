"""Run with:  python -m pytest tests -q"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from ask_data import compare_groups, count_collisions, load_data, severe_share


@pytest.fixture(scope="module")
def df():
    return load_data()


# count_collisions (already finished)
def test_counts_every_collision(df):
    assert count_collisions(df) == 48201


def test_counts_with_two_filters(df):
    assert count_collisions(df, {"collision_severity": "Fatal", "day_of_week": "Saturday"}) == 110


def test_spelling_mistake_is_an_error_not_zero(df):
    with pytest.raises(ValueError):
        count_collisions(df, {"day_of_week": "Saterday"})


def test_unknown_column_is_an_error(df):
    with pytest.raises(ValueError):
        count_collisions(df, {"driver_name": "Bob"})


# compare_groups (your turn 1)
def test_fatal_collisions_by_day(df):
    result = compare_groups(df, "day_of_week", {"collision_severity": "Fatal"})
    assert result["Saturday"] == 110
    assert result["Monday"] == 88
    assert list(result)[0] == "Saturday"


def test_collisions_by_month(df):
    result = compare_groups(df, "month")
    assert result["May"] == 8480
    assert len(result) == 6
    assert sum(result.values()) == 48201


def test_compare_groups_rejects_unknown_column(df):
    with pytest.raises(ValueError):
        compare_groups(df, "driver_name")


# severe_share (your turn 2)
def test_severe_share_by_day(df):
    result = severe_share(df, "day_of_week")
    assert result["Sunday"] == 29.0
    assert result["Tuesday"] == 24.3
    assert list(result)[0] == "Sunday"


def test_severe_share_uses_filters(df):
    result = severe_share(df, "urban_or_rural_area", {"day_of_week": "Sunday"})
    assert result["Rural"] > result["Urban"]


def test_severe_share_rejects_unknown_column(df):
    with pytest.raises(ValueError):
        severe_share(df, "driver_name")
