"""Counting functions for the "Ask the data" assistant.

The AI model only chooses which function to call and with which settings.
These functions do the counting, so every number comes from the data.
"""

from pathlib import Path

import pandas as pd

DATA_FILE = Path(__file__).parent / "refined_collisions.csv"

# The only columns a question may filter or group by.
ALLOWED_COLUMNS = [
    "collision_severity",
    "day_of_week",
    "month",
    "hour",
    "road_type",
    "speed_limit",
    "weather_conditions",
    "light_conditions",
    "road_surface_conditions",
    "urban_or_rural_area",
]


def load_data():
    """Read only the columns the assistant needs."""
    return pd.read_csv(DATA_FILE, usecols=ALLOWED_COLUMNS)


def check_column(column):
    if column not in ALLOWED_COLUMNS:
        raise ValueError(f"Unknown column: {column}. Use one of: {', '.join(ALLOWED_COLUMNS)}")


def apply_filters(df, filters):
    """Keep only the rows that match every filter, e.g. {"day_of_week": "Sunday"}.

    Unknown columns or values raise a ValueError. Without that check, a spelling
    mistake would quietly give the answer 0, which looks like a real result.
    """
    for column, value in (filters or {}).items():
        check_column(column)
        if value not in df[column].unique():
            raise ValueError(f"Unknown value for {column}: {value}")
        df = df[df[column] == value]
    return df


def count_collisions(df, filters=None):
    """How many collisions match the filters?

    count_collisions(df, {"collision_severity": "Fatal"}) -> 674
    """
    return len(apply_filters(df, filters))


def compare_groups(df, group_by, filters=None):
    """Count collisions in each group, biggest group first.

    compare_groups(df, "day_of_week", {"collision_severity": "Fatal"})
    -> {"Saturday": 110, "Thursday": 105, ...}
    """
    check_column(group_by)
    return apply_filters(df, filters)[group_by].value_counts().to_dict()


def severe_share(df, group_by, filters=None):
    """What percentage of each group was Fatal or Serious? Biggest first, 1 decimal place.

    severe_share(df, "day_of_week") -> {"Sunday": 29.0, "Saturday": 27.7, ...}
    """
    check_column(group_by)
    rows = apply_filters(df, filters)
    is_severe = rows["collision_severity"].isin(["Fatal", "Serious"])
    # The average of True/False values is the share that are True.
    share = is_severe.groupby(rows[group_by]).mean() * 100
    return share.round(1).sort_values(ascending=False).to_dict()
