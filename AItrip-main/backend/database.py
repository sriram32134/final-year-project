"""
AITrip Database Layer.
Connects to PostgreSQL (via DATABASE_URL) with automatic, graceful fallback to SQLite
so the application runs out-of-the-box in any local environment.
"""

import os
import logging
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:admin123@localhost:5432/myapp")
if DATABASE_URL.startswith("DATABASE_URL="):
    DATABASE_URL = DATABASE_URL.split("=", 1)[1]

# Determine engine with PostgreSQL primary and SQLite fallback
engine = None
try:
    if DATABASE_URL.startswith("postgresql"):
        # Test if postgres driver & connection works
        test_engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={"connect_timeout": 3})
        with test_engine.connect() as conn:
            pass
        engine = test_engine
        logger.info("Connected successfully to PostgreSQL database.")
except Exception as e:
    logger.warning(f"PostgreSQL connection unavailable ({e}). Falling back to local SQLite database.")

if engine is None:
    sqlite_url = "sqlite:///./aitrip.db"
    engine = create_engine(sqlite_url, connect_args={"check_same_thread": False})
    logger.info("Using SQLite local database (aitrip.db).")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def _ensure_schema_migrations():
    """Safely adds newly introduced columns to existing SQLite/PostgreSQL tables."""
    migrations = {
        "trips": [
            ("start_date", "VARCHAR"),
            ("end_date", "VARCHAR"),
            ("plan_payload_json", "TEXT"),
        ],
        "trip_revisions": [
            ("before_snapshot_json", "TEXT"),
            ("after_snapshot_json", "TEXT"),
            ("preserved_bookings_json", "TEXT"),
        ],
        "booking_records": [
            ("booking_mode", "VARCHAR DEFAULT 'external_checkout'"),
            ("idempotency_key", "VARCHAR"),
            ("supplier_evidence_json", "TEXT"),
            ("is_sandbox", "BOOLEAN DEFAULT 0"),
            ("cancellation_policy", "TEXT"),
            ("error_message", "TEXT"),
        ],
    }
    try:
        insp = inspect(engine)
        existing_tables = set(insp.get_table_names())
        with engine.begin() as conn:
            for table_name, cols in migrations.items():
                if table_name not in existing_tables:
                    continue
                current_cols = {c["name"] for c in insp.get_columns(table_name)}
                for col_name, col_type in cols:
                    if col_name not in current_cols:
                        pg_type = col_type.replace("DEFAULT 0", "DEFAULT FALSE") if engine.dialect.name == "postgresql" else col_type
                        conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {pg_type}"))
                        logger.info(f"Migrated {table_name}.{col_name} ({pg_type})")
    except Exception as e:
        logger.warning(f"Schema migration check warning: {e}")


def init_db():
    from backend.models import db_models
    Base.metadata.create_all(bind=engine)
    _ensure_schema_migrations()
    logger.info("Database tables verified and initialized successfully.")
