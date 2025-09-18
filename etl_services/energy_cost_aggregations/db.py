"""
Database utilities for energy cost aggregation ETL.

This module centralizes creation of a SQLAlchemy Engine based on a
`DATABASE_URL` environment variable (optionally loaded from a `.env`
file via `python-dotenv`), and provides a helper to initialize the
database schema by executing `schema.sql`.

Environment
-----------
DATABASE_URL : str
    SQLAlchemy URL, e.g. 'postgresql+psycopg://user:pass@host:5432/dbname'.
"""

from __future__ import annotations
import os
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from dotenv import load_dotenv


def get_engine() -> Engine:
    """Create and return a SQLAlchemy engine configured from the environment.

    Loads variables from a `.env` file in the current working directory
    (if present) and reads ``DATABASE_URL`` to construct the engine.
    The engine enables ``pool_pre_ping=True`` so stale connections are
    detected and refreshed automatically—useful when containers restart.

    Returns:
        Engine: A live SQLAlchemy Engine bound to the configured database.

    Raises:
        RuntimeError: If ``DATABASE_URL`` is not defined.
    """
    load_dotenv()
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL not set. Add it to your environment or .env file.")
    return create_engine(url, pool_pre_ping=True)


def init_db(engine: Engine) -> None:
    """Create database objects by executing the local ``schema.sql`` file.

    This is idempotent if your SQL uses `CREATE TABLE IF NOT EXISTS`
    and similar guards. Call this once at startup before running ETL/API
    services.

    Args:
        engine: The SQLAlchemy Engine used to execute the schema.

    Side Effects:
        Executes the SQL statements contained in ``schema.sql`` located
        next to this module, applying them to the database connected via
        ``engine``.

    Raises:
        OSError: If ``schema.sql`` cannot be read.
        sqlalchemy.exc.SQLAlchemyError: If applying the schema fails.
    """
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()
    with engine.begin() as conn:
        conn.exec_driver_sql(schema_sql)
