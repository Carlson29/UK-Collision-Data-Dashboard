"""Checks the wording shown under each answer."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from ask_tab import describe_call, result_table


def test_describes_what_was_counted():
    call = {
        "function": "compare_groups",
        "settings": {"group_by": "day_of_week", "filters": {"collision_severity": "Fatal", "hour": 17}},
        "result": {"Saturday": 1234},
    }
    assert describe_call(call) == "Counted collisions for each day of week, where collision severity is Fatal and hour is 17"
    assert "1,234" in str(result_table(call))


def test_shares_are_shown_as_percentages():
    call = {"function": "severe_share", "settings": {"group_by": "month", "filters": {}}, "result": {"May": 26.9}}
    assert describe_call(call) == "Percentage fatal or serious for each month"
    assert "26.9%" in str(result_table(call))
