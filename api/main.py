from __future__ import annotations

import os
from datetime import date
from typing import Annotated, Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text, bindparam, Date
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

APP_NAME = "Round 3 API"
app = FastAPI(title=APP_NAME, version="1.0.0")

# ------------------------------- CORS --------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # dev-friendly; restrict in prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------------------- DB --------------------------------
def get_engine() -> Engine:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL not set")
    return create_engine(url, pool_pre_ping=True)

engine = get_engine()

# --------------------------- Mocked AuthZ ---------------------------
# Send header:  X-Mock-User: A | B | Manager
# A -> {"Venue_A"}; B -> {"Venue_B"}; Manager -> {"Venue_A","Venue_B"}
class Principal(BaseModel):
    user: Literal["A", "B", "Manager"]
    allowed_venues: set[str]

MOCK_VENUE_MAP = {
    "A": {"Venue_A"},
    "B": {"Venue_B"},
    "Manager": {"Venue_A", "Venue_B"},
}

async def get_principal(
    x_mock_user: Annotated[Optional[str], Header(alias="X-Mock-User")]
) -> Principal:
    if not x_mock_user:
        raise HTTPException(status_code=401, detail="Missing X-Mock-User header")
    if x_mock_user not in MOCK_VENUE_MAP:
        raise HTTPException(status_code=401, detail="Unknown mock user")
    return Principal(user=x_mock_user, allowed_venues=MOCK_VENUE_MAP[x_mock_user])

# ------------------------------ Models ------------------------------
class DailyUsage(BaseModel):
    venue_id: str
    usage_date: date
    total_kwh: float = Field(..., description="Sum of kWh for the day")
    total_cost: float = Field(..., description="Sum of kWh * cost/kWh for the day")

class WeeklyUsage(BaseModel):
    venue_id: str
    week_start: date
    week_end: date
    total_kwh: float
    total_cost: float

# ------------------------------ Routes ------------------------------
@app.get("/healthz")
def health():
    return {"status": "ok", "service": APP_NAME}

@app.get("/whoami")
def whoami(principal: Annotated[Principal, Depends(get_principal)]):
    return {"user": principal.user, "allowed_venues": sorted(principal.allowed_venues)}

@app.get("/usage/{venue_id}", response_model=list[DailyUsage] | list[WeeklyUsage])
def get_usage(
    venue_id: str,
    principal: Annotated[Principal, Depends(get_principal)],
    granularity: Literal["daily", "weekly"] = Query("daily"),
    start: Optional[date] = Query(None, description="inclusive start date"),
    end: Optional[date] = Query(None, description="inclusive end date"),
    limit: int = Query(500, ge=1, le=5000),
    offset: int = Query(0, ge=0),
):
    # Which venues are being requested?
    requested = principal.allowed_venues if venue_id.lower() == "all" else {venue_id}

    # Enforce access control
    if not requested.issubset(principal.allowed_venues):
        raise HTTPException(status_code=403, detail="Not authorized for requested venue(s)")

    if granularity == "daily":
        sql = text("""
            SELECT venue_id, usage_date, total_kwh, total_cost
            FROM energy_agg_daily
            WHERE venue_id IN :venues
              AND (:start IS NULL OR usage_date >= :start)
              AND (:end   IS NULL OR usage_date <= :end)
            ORDER BY venue_id, usage_date
            LIMIT :limit OFFSET :offset
        """).bindparams(
            bindparam("venues", expanding=True),
            bindparam("start", type_=Date),
            bindparam("end",   type_=Date),
        )
        params = {"venues": list(requested), "start": start, "end": end,
                  "limit": limit, "offset": offset}
        try:
            with engine.begin() as conn:
                rows = conn.execute(sql, params).mappings().all()
        except SQLAlchemyError as e:
            raise HTTPException(status_code=500, detail=str(e))
        return [DailyUsage(**r) for r in rows]

    # weekly
    sql = text("""
        SELECT venue_id, week_start, week_end, total_kwh, total_cost
        FROM energy_agg_weekly
        WHERE venue_id IN :venues
          AND (:start IS NULL OR week_start >= :start)
          AND (:end   IS NULL OR week_start <= :end)
        ORDER BY venue_id, week_start
        LIMIT :limit OFFSET :offset
    """).bindparams(
        bindparam("venues", expanding=True),
        bindparam("start", type_=Date),
        bindparam("end",   type_=Date),
    )
    params = {"venues": list(requested), "start": start, "end": end,
              "limit": limit, "offset": offset}
    try:
        with engine.begin() as conn:
            rows = conn.execute(sql, params).mappings().all()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=500, detail=str(e))
    return [WeeklyUsage(**r) for r in rows]

# -------------------------- Upload & refresh --------------------------
# Manager-only: upload a CSV and refresh aggregates (runs ETL in-process)
@app.post("/admin/upload_csv")
def upload_csv(
    principal: Annotated[Principal, Depends(get_principal)],  # <-- non-default first
    file: UploadFile = File(...),
):
    # Only Manager can refresh
    if principal.user != "Manager":
        raise HTTPException(status_code=403, detail="Only Manager can upload")

    # Import ETL helpers
    try:
        from energy_cost_aggregations.db import get_engine as etl_engine, init_db as etl_init
        from energy_cost_aggregations.transform import load_csv, aggregate_daily, aggregate_weekly
        from energy_cost_aggregations.main import upsert_daily, upsert_weekly
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ETL import error: {e}")

    # Save the uploaded file to a temp path
    import tempfile
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp:
            tmp.write(file.file.read())
            tmp_path = tmp.name
    finally:
        file.file.close()

    try:
        eng = etl_engine()   # uses same DATABASE_URL
        etl_init(eng)
        df = load_csv(tmp_path)
        daily = aggregate_daily(df)
        weekly = aggregate_weekly(df)
        upsert_daily(eng, daily)
        upsert_weekly(eng, weekly)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ETL failed: {e}")
    finally:
        try:
            os.remove(tmp_path)
        except Exception:
            pass

    return {"status": "ok", "daily_rows": int(len(daily)), "weekly_rows": int(len(weekly))}
