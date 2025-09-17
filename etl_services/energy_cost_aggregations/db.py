from __future__ import annotations
import os
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from dotenv import load_dotenv

def get_engine() -> Engine:
    load_dotenv()
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL not set. Add it to your environment or .env file.")
    return create_engine(url, pool_pre_ping=True)

def init_db(engine: Engine) -> None:
    import os
    schema_sql = open(os.path.join(os.path.dirname(__file__), "schema.sql"), "r", encoding="utf-8").read()
    with engine.begin() as conn:
        conn.exec_driver_sql(schema_sql)
