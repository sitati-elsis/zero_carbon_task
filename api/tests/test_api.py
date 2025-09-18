from __future__ import annotations
import os
import importlib
import pytest
from sqlalchemy import text

@pytest.fixture(scope="session")
def main(tmp_path_factory):
    """
    Boot the API against a disposable SQLite DB.
    We set DATABASE_URL before importing api.main so its engine binds to our test DB.
    """
    db_file = tmp_path_factory.mktemp("db") / "api_test.db"
    os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{db_file}"

    import api.main as main
    importlib.reload(main)  # ensures engine is created using the test DATABASE_URL

    # Create schema + seed a few rows
    with main.engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE IF EXISTS energy_agg_daily;")
        conn.exec_driver_sql("DROP TABLE IF EXISTS energy_agg_weekly;")
        conn.exec_driver_sql("""
            CREATE TABLE energy_agg_daily (
                venue_id    TEXT NOT NULL,
                usage_date  DATE NOT NULL,
                total_kwh   REAL NOT NULL,
                total_cost  REAL NOT NULL,
                PRIMARY KEY (venue_id, usage_date)
            );
        """)
        conn.exec_driver_sql("""
            CREATE TABLE energy_agg_weekly (
                venue_id    TEXT NOT NULL,
                week_start  DATE NOT NULL,
                week_end    DATE NOT NULL,
                total_kwh   REAL NOT NULL,
                total_cost  REAL NOT NULL,
                PRIMARY KEY (venue_id, week_start)
            );
        """)

        # Seed a minimal but representative dataset
        conn.execute(text("""
            INSERT INTO energy_agg_daily (venue_id, usage_date, total_kwh, total_cost)
            VALUES (:v, :d, :k, :c)
        """), [
            {"v": "Venue_A", "d": "2024-01-01", "k": 15.0, "c": 3.0},
            {"v": "Venue_A", "d": "2024-01-02", "k": 3.0,  "c": 1.5},
            {"v": "Venue_B", "d": "2024-01-01", "k": 10.0, "c": 5.0},
        ])

        conn.execute(text("""
            INSERT INTO energy_agg_weekly (venue_id, week_start, week_end, total_kwh, total_cost)
            VALUES (:v, :ws, :we, :k, :c)
        """), [
            {"v": "Venue_A", "ws": "2024-01-01", "we": "2024-01-07", "k": 18.0, "c": 4.5},
            {"v": "Venue_B", "ws": "2024-01-01", "we": "2024-01-07", "k": 10.0, "c": 5.0},
        ])

    return main

@pytest.fixture()
def client(main):
    from fastapi.testclient import TestClient
    return TestClient(main.app)

def test_health(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

def test_authz_forbidden_userA_on_venueB(client):
    r = client.get("/usage/Venue_B?granularity=daily", headers={"X-Mock-User": "A"})
    assert r.status_code == 403

def test_daily_userA_ok(client):
    r = client.get(
        "/usage/Venue_A?granularity=daily&start=2024-01-01&end=2024-01-02",
        headers={"X-Mock-User": "A"},
    )
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 2
    assert {row["usage_date"] for row in data} == {"2024-01-01", "2024-01-02"}
    for row in data:
        assert row["venue_id"] == "Venue_A"

def test_weekly_manager_all(client):
    r = client.get(
        "/usage/all?granularity=weekly&start=2024-01-01&end=2024-01-31",
        headers={"X-Mock-User": "Manager"},
    )
    assert r.status_code == 200
    data = r.json()
    # We seeded two rows, one per venue
    assert len(data) == 2
    assert {row["venue_id"] for row in data} == {"Venue_A", "Venue_B"}
    for row in data:
        assert row["week_start"] == "2024-01-01"
        assert row["week_end"] == "2024-01-07"
