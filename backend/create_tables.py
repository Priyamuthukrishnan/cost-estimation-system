"""
create_tables.py
----------------
Standalone script that creates all database tables in Neon PostgreSQL
by calling SQLAlchemy's create_all() against the shared metadata.

Usage
-----
    # From the backend/ directory (with venv activated):
    python create_tables.py

What it does
------------
1. Loads DATABASE_URL from the .env file.
2. Imports every ORM model (via app.models) so their Table definitions
   are registered with Base.metadata before DDL is executed.
3. Calls Base.metadata.create_all(engine) -- safe to run multiple times
   (uses IF NOT EXISTS under the hood).
4. Prints a confirmation table list on success.
"""

import sys
import os

# Force UTF-8 output on Windows terminals that default to cp1252
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# Make sure the backend/ directory is on sys.path so `app.*` imports resolve
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import inspect, text

# -- Load config & engine -----------------------------------------------------
from app.core.config import settings
from app.db.database import Base, engine

# -- Import ALL models to populate Base.metadata ------------------------------
# This single import triggers the models package __init__.py which
# imports every individual model module.
import app.models  # noqa: F401 -- side-effect import required


def create_tables() -> None:
    """Create all tables defined in Base.metadata if they do not yet exist."""

    print("=" * 60)
    print("  RFQ Cost Estimation -- Database Table Creation")
    print("=" * 60)

    # Verify connectivity first
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("\n[OK]  Connected to Neon PostgreSQL successfully.\n")
    except Exception as exc:
        print(f"\n[ERROR]  Cannot connect to database:\n  {exc}")
        sys.exit(1)

    # Create tables
    print("[...] Running Base.metadata.create_all() ...\n")
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as exc:
        print(f"[ERROR]  Table creation failed:\n  {exc}")
        sys.exit(1)

    # Report what was created / already exists
    inspector = inspect(engine)
    tables = inspector.get_table_names()

    print(f"[OK]  Tables in database ({len(tables)} total):\n")
    for table in sorted(tables):
        print(f"      - {table}")

    print("\n[DONE]  All tables are ready.\n")


if __name__ == "__main__":
    create_tables()
