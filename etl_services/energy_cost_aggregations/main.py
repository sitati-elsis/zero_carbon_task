"""ETL entrypoint and UPSERT helpers for energy usage data.

This module:
- Loads a CSV of raw usage readings.
- Computes daily and weekly aggregates.
- Optionally inserts raw rows (for auditing).
- UPSERTs aggregates into Postgres tables using `ON CONFLICT`.

Tables expected (created by `init_db`):
- raw_energy_usage(venue_id, usage_date, kwh, cost_per_kwh)
- energy_agg_daily(venue_id, usage_date, total_kwh, total_cost)
- energy_agg_weekly(venue_id, week_start, week_end, total_kwh, total_cost)
"""

from __future__ import annotations

import argparse
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from energy_cost_aggregations.db import get_engine, init_db
from energy_cost_aggregations.transform import (
    load_csv,
    aggregate_daily,
    aggregate_weekly,
)


def upsert_daily(engine: Engine, daily_df: pd.DataFrame) -> None:
    """UPSERT daily aggregates into ``energy_agg_daily``.

    The DataFrame is expected to have the columns:
    ``venue_id``, ``date`` (daily grain), ``total_kwh``, ``total_cost``.
    Internally we rename ``date`` → ``usage_date`` to match the schema.

    Args:
        engine: SQLAlchemy Engine connected to the target database.
        daily_df: Daily aggregate DataFrame.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: If the statement execution fails.
    """
    sql = text(
        """
        INSERT INTO energy_agg_daily (venue_id, usage_date, total_kwh, total_cost)
        VALUES (:venue_id, :usage_date, :total_kwh, :total_cost)
        ON CONFLICT (venue_id, usage_date) DO UPDATE SET
            total_kwh = EXCLUDED.total_kwh,
            total_cost = EXCLUDED.total_cost
        """
    )
    # map DataFrame's 'date' -> SQL param 'usage_date'
    payload = (
        daily_df.rename(columns={"date": "usage_date"})[
            ["venue_id", "usage_date", "total_kwh", "total_cost"]
        ].to_dict(orient="records")
    )
    with engine.begin() as conn:
        conn.execute(sql, payload)


def upsert_weekly(engine: Engine, weekly_df: pd.DataFrame) -> None:
    """UPSERT weekly aggregates into ``energy_agg_weekly``.

    The DataFrame is expected to have the columns:
    ``venue_id``, ``week_start``, ``week_end``, ``total_kwh``, ``total_cost``.

    Args:
        engine: SQLAlchemy Engine connected to the target database.
        weekly_df: Weekly aggregate DataFrame.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: If the statement execution fails.
    """
    sql = text(
        """
        INSERT INTO energy_agg_weekly (venue_id, week_start, week_end, total_kwh, total_cost)
        VALUES (:venue_id, :week_start, :week_end, :total_kwh, :total_cost)
        ON CONFLICT (venue_id, week_start) DO UPDATE SET
            week_end  = EXCLUDED.week_end,
            total_kwh = EXCLUDED.total_kwh,
            total_cost = EXCLUDED.total_cost
        """
    )
    with engine.begin() as conn:
        conn.execute(sql, weekly_df.to_dict(orient="records"))


def load_raw(engine: Engine, df: pd.DataFrame) -> None:
    """Insert raw usage rows into ``raw_energy_usage`` for auditing.

    Input DataFrame must include columns:
    ``venue_id``, ``datetime`` (ISO string), ``kWh``, ``cost/kWh (£)``.

    Args:
        engine: SQLAlchemy Engine connected to the target database.
        df: Raw readings as loaded from CSV.

    Notes:
        - ``datetime`` is converted to a date (UTC-naive) for ``usage_date``.
        - Values are coerced to ``float`` to avoid type ambiguity.

    Raises:
        ValueError: If required columns are missing.
        sqlalchemy.exc.SQLAlchemyError: If the insert fails.
    """
    required = {"venue_id", "datetime", "kWh", "cost/kWh (£)"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    sql = text(
        """
        INSERT INTO raw_energy_usage (venue_id, usage_date, kwh, cost_per_kwh)
        VALUES (:venue_id, :usage_date, :kwh, :cost_per_kwh)
        """
    )
    with engine.begin() as conn:
        rows = [
            {
                "venue_id": r["venue_id"],
                "usage_date": pd.to_datetime(r["datetime"]).date(),
                "kwh": float(r["kWh"]),
                "cost_per_kwh": float(r["cost/kWh (£)"]),
            }
            for _, r in df.iterrows()
        ]
        conn.execute(sql, rows)


def main() -> None:
    """CLI entrypoint: run the ETL for a single CSV file.

    Workflow:
      1) Create engine and ensure schema exists.
      2) Load CSV to DataFrame.
      3) Compute daily & weekly aggregates.
      4) Optionally insert raw rows.
      5) UPSERT aggregates.

    CLI:
        python -m energy_cost_aggregations.main path/to/file.csv [--no-raw]

    Flags:
        --no-raw: Skip inserting into ``raw_energy_usage``.

    Prints:
        A one-line summary of row counts loaded/upserted.
    """
    parser = argparse.ArgumentParser(description="ETL for energy usage CSVs")
    parser.add_argument("csv_path", help="Path to CSV file to ingest")
    parser.add_argument("--no-raw", action="store_true", help="Skip inserting raw rows")
    args = parser.parse_args()

    engine = get_engine()
    init_db(engine)

    df = load_csv(args.csv_path)
    daily = aggregate_daily(df)
    weekly = aggregate_weekly(df)

    if not args.no_raw:
        load_raw(engine, df)

    upsert_daily(engine, daily)
    upsert_weekly(engine, weekly)
    print(
        f"Loaded {len(df)} raw rows, {len(daily)} daily rows, {len(weekly)} weekly rows."
    )


if __name__ == "__main__":
    main()
