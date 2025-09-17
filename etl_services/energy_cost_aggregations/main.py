from __future__ import annotations
import argparse
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine
from energy_cost_aggregations.db import get_engine, init_db
from energy_cost_aggregations.transform import load_csv, aggregate_daily, aggregate_weekly

def upsert_daily(engine, daily_df):
    sql = text("""
        INSERT INTO energy_agg_daily (venue_id, usage_date, total_kwh, total_cost)
        VALUES (:venue_id, :usage_date, :total_kwh, :total_cost)
        ON CONFLICT (venue_id, usage_date) DO UPDATE SET
            total_kwh = EXCLUDED.total_kwh,
            total_cost = EXCLUDED.total_cost
    """)
    # map DataFrame's 'date' -> SQL param 'usage_date'
    payload = (
        daily_df
        .rename(columns={"date": "usage_date"})
        [["venue_id", "usage_date", "total_kwh", "total_cost"]]
        .to_dict(orient="records")
    )
    with engine.begin() as conn:
        conn.execute(sql, payload)

def upsert_weekly(engine: Engine, weekly_df):
    sql = text("""
        INSERT INTO energy_agg_weekly (venue_id, week_start, week_end, total_kwh, total_cost)
        VALUES (:venue_id, :week_start, :week_end, :total_kwh, :total_cost)
        ON CONFLICT (venue_id, week_start) DO UPDATE SET
            week_end  = EXCLUDED.week_end,
            total_kwh = EXCLUDED.total_kwh,
            total_cost = EXCLUDED.total_cost
    """)
    with engine.begin() as conn:
        conn.execute(sql, weekly_df.to_dict(orient="records"))

def load_raw(engine: Engine, df):
    sql = text("""
        INSERT INTO raw_energy_usage (venue_id, usage_date, kwh, cost_per_kwh)
        VALUES (:venue_id, :usage_date, :kwh, :cost_per_kwh)
    """)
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

def main():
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
    print(f"Loaded {len(df)} raw rows, {len(daily)} daily rows, {len(weekly)} weekly rows.")

if __name__ == "__main__":
    main()
