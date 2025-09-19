"""Unit tests for daily and weekly aggregation helpers.

These tests verify:
- Multiple readings on the same calendar day are summed correctly.
- Weekly buckets start on Monday and cover Monday–Sunday inclusively.
"""

from __future__ import annotations

import pandas as pd
from energy_cost_aggregations.transform import aggregate_daily, aggregate_weekly


def test_daily_aggregation_handles_multiple_rows_per_day():
    """Rows on the same day should aggregate to a single daily total.

    Scenario:
        - Two readings on 2024-01-01 for venue A (10 kWh @ £0.2, 5 kWh @ £0.2)
        - One reading on 2024-01-02 for venue A (3 kWh @ £0.5)

    Expectations:
        - For 2024-01-01: total_kwh = 15, total_cost = 10*0.2 + 5*0.2 = 3.0
    """
    data = pd.DataFrame({
        "venue_id": ["A","A","A"],
        "datetime": ["2024-01-01T03:00:00","2024-01-01T16:00:00","2024-01-02T12:00:00"],
        "kWh": [10, 5, 3],
        "cost/kWh (£)": [0.2, 0.2, 0.5],
    })
    daily = aggregate_daily(data)
    row = daily.loc[daily["date"] == pd.to_datetime("2024-01-01").date()].iloc[0]
    assert abs(row["total_kwh"] - 15) < 1e-9
    assert abs(row["total_cost"] - 3.0) < 1e-9


def test_weekly_aggregation_week_starts_monday():
    """Weekly aggregation should use Monday as week start (Mon–Sun inclusive).

    Scenario:
        - Readings on Tue 2024-01-01, Sat 2024-01-06, Sun 2024-01-07 (ISO week)
    Expectations:
        - week_start = 2024-01-01 (Monday of that week)
        - week_end   = 2024-01-07 (Sunday)
        - total_kwh  = 10 + 5 + 2 = 17
        - total_cost = sum(kWh) when £/kWh = 1.0
    """
    data = pd.DataFrame({
        "venue_id": ["A","A","A"],
        "datetime": ["2024-01-01T00:00:00","2024-01-06T00:00:00","2024-01-07T00:00:00"],  # Mon=2024-01-01, Sun=2024-01-07
        "kWh": [10, 5, 2],
        "cost/kWh (£)": [1.0, 1.0, 1.0],
    })
    weekly = aggregate_weekly(data)
    # Everything falls into week starting Monday 2024-01-01
    ws = pd.to_datetime("2024-01-01").date()
    we = pd.to_datetime("2024-01-07").date()
    row = weekly.iloc[0]
    assert row["week_start"] == ws
    assert row["week_end"] == we
    assert abs(row["total_kwh"] - 17) < 1e-9
    assert abs(row["total_cost"] - 17) < 1e-9
