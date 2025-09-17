
from __future__ import annotations
import pandas as pd
from pandas.api.types import is_datetime64_any_dtype, is_numeric_dtype

REQUIRED_COLS = ["venue_id", "datetime", "kWh", "cost/kWh (£)"]

def _validate_columns(df: pd.DataFrame) -> None:
    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

def _coerce_types(df: pd.DataFrame) -> pd.DataFrame:
    """Make functions tolerant of raw strings in tests or ad-hoc calls."""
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
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    _validate_columns(df)
    # keep load_csv strict as before
    df["datetime"] = pd.to_datetime(df["datetime"])
    df["kWh"] = pd.to_numeric(df["kWh"])
    df["cost/kWh (£)"] = pd.to_numeric(df["cost/kWh (£)"])
    df["row_cost"] = df["kWh"] * df["cost/kWh (£)"]
    return df

def aggregate_daily(df: pd.DataFrame) -> pd.DataFrame:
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