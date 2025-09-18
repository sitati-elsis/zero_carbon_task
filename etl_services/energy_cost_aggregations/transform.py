"""Transform helpers for energy usage CSVs.

This module provides:
- Strict CSV loading with normalized dtypes.
- Daily and weekly aggregation utilities.
- Lightweight validation + coercion helpers to make functions more
  tolerant of ad-hoc data (e.g., in tests).

Expected input columns:
    - venue_id
    - datetime (ISO string or datetime-like)
    - kWh
    - cost/kWh (£)

Derived columns:
    - row_cost = kWh * cost/kWh (£)
"""

from __future__ import annotations

import pandas as pd
from pandas.api.types import is_datetime64_any_dtype, is_numeric_dtype

# Columns required by all public transforms.
REQUIRED_COLS = ["venue_id", "datetime", "kWh", "cost/kWh (£)"]


def _validate_columns(df: pd.DataFrame) -> None:
    """Ensure the required columns are present.

    Args:
        df: Input DataFrame.

    Raises:
        ValueError: If any of ``REQUIRED_COLS`` are missing.
    """
    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")


def _coerce_types(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce commonly-misaligned dtypes and compute ``row_cost`` if missing.

    This is intentionally forgiving to support unit tests or ad-hoc calls
    where columns may be strings instead of numeric/datetime types.

    Coercions:
        - ``datetime`` → datetime64 (errors become NaT)
        - ``kWh`` → float (errors become NaN)
        - ``cost/kWh (£)`` → float (errors become NaN)
        - If ``row_cost`` not present, create as ``kWh * cost/kWh (£)``

    Args:
        df: Input DataFrame (not modified in-place).

    Returns:
        A copy with coerced types and ``row_cost`` present.
    """
    out = df.copy()
    if "datetime" in out and not is_datetime64_any_dtype(out["datetime"]):
        out["datetime"] = pd.to_datetime(out["datetime"], errors="coerce")
    if not is_numeric_dtype(out["kWh"]):
        out["kWh"] = pd.to_numeric(out["kWh"], errors="coerce")
    if not is_numeric_dtype(out["cost/kWh (£)"]):
        out["cost/kWh (£)"] = pd.to_numeric(out["cost/kWh (£)"], errors="coerce")
    # compute row_cost if missing
    if "row_cost" not in out.columns:
        out["row_cost"] = out["kWh"] * out["cost/kWh (£)"]
    return out


def load_csv(path: str) -> pd.DataFrame:
    """Load the CSV from disk with strict parsing and derived ``row_cost``.

    Unlike ``_coerce_types``, this function is intentionally strict:
    parsing errors will raise (no silent coercion), so upstream issues are
    caught early.

    Steps:
        1) Read CSV.
        2) Trim header whitespace.
        3) Validate required columns.
        4) Parse ``datetime`` and numeric columns strictly.
        5) Compute ``row_cost`` = ``kWh * cost/kWh (£)``.

    Args:
        path: Filesystem path to the CSV file.

    Returns:
        DataFrame with normalized dtypes and a ``row_cost`` column.

    Raises:
        ValueError / ParserError: If parsing fails or columns are missing.
    """
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    _validate_columns(df)
    # keep load_csv strict as before
    df["datetime"] = pd.to_datetime(df["datetime"])
    df["kWh"] = pd.to_numeric(df["kWh"])
    df["cost/kWh (£)"] = pd.to_numeric(df["cost/kWh (£)"])
    df["row_cost"] = df["kWh"] * df["cost/kWh (£)"])
    return df


def aggregate_daily(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate to daily totals per venue.

    Output columns:
        - venue_id
        - date (Python ``datetime.date``)
        - total_kwh (sum of kWh for the day)
        - total_cost (sum of kWh * cost/kWh for the day)

    Args:
        df: Input DataFrame (raw or already-coerced).

    Returns:
        DataFrame of daily aggregates per venue/date.

    Raises:
        ValueError: If required columns are missing or ``datetime`` has NaT.
    """
    _validate_columns(df)
    df = _coerce_types(df)
    if df["datetime"].isna().any():
        raise ValueError("Invalid values in 'datetime'.")
    df["date"] = df["datetime"].dt.date
    daily = (
        df.groupby(["venue_id", "date"], as_index=False)
          .agg(total_kwh=("kWh", "sum"), total_cost=("row_cost", "sum"))
    )
    return daily


def aggregate_weekly(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate to weekly totals per venue (weeks start on Monday).

    Week boundaries:
        - ``week_start``: Monday of the ISO week for each reading.
        - ``week_end``: Sunday of the same week (inclusive).

    Output columns:
        - venue_id
        - week_start (date)
        - week_end (date)
        - total_kwh
        - total_cost

    Args:
        df: Input DataFrame (raw or already-coerced).

    Returns:
        DataFrame of weekly aggregates per venue/week.

    Raises:
        ValueError: If required columns are missing or ``datetime`` has NaT.
    """
    _validate_columns(df)
    df = _coerce_types(df)
    if df["datetime"].isna().any():
        raise ValueError("Invalid values in 'datetime'.")
    dts = pd.to_datetime(df["datetime"])
    week_start = (dts - pd.to_timedelta(dts.dt.weekday, unit="D")).dt.date  # Monday
    df["week_start"] = week_start
    df["week_end"] = (pd.to_datetime(df["week_start"]) + pd.to_timedelta(6, unit="D")).dt.date
    weekly = (
        df.groupby(["venue_id", "week_start", "week_end"], as_index=False)
          .agg(total_kwh=("kWh", "sum"), total_cost=("row_cost", "sum"))
    )
    return weekly
