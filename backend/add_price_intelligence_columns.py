"""
add_price_intelligence_columns.py
----------------------------------
Standalone migration script — adds AI Price Intelligence columns to
bom_items and ai_suggestions tables.

Run from the backend/ directory:
    python add_price_intelligence_columns.py

Safe to run multiple times — uses IF NOT EXISTS / column presence checks.
"""

import os
import sys

# Ensure the backend package is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import create_engine, text
from app.core.config import settings


def column_exists(conn, table: str, column: str) -> bool:
    result = conn.execute(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = :table AND column_name = :column"
        ),
        {"table": table, "column": column},
    )
    return result.fetchone() is not None


def type_exists(conn, type_name: str) -> bool:
    result = conn.execute(
        text("SELECT 1 FROM pg_type WHERE typname = :name"),
        {"name": type_name},
    )
    return result.fetchone() is not None


def run_migration():
    engine = create_engine(settings.DATABASE_URL)

    migrations = []

    with engine.begin() as conn:

        # ── ENUM types ────────────────────────────────────────────────────────

        if not type_exists(conn, "pricesource"):
            conn.execute(text(
                "CREATE TYPE pricesource AS ENUM "
                "('MASTER_DB', 'AI_WEB_SEARCH', 'GEMINI_FALLBACK', 'BOM_DOC', 'MANUAL')"
            ))
            migrations.append("Created ENUM type: pricesource")

        if not type_exists(conn, "pricestatus"):
            conn.execute(text(
                "CREATE TYPE pricestatus AS ENUM "
                "('FOUND', 'AI_SUGGESTED', 'MANUAL_ENTERED', 'NOT_FOUND')"
            ))
            migrations.append("Created ENUM type: pricestatus")

        # ── bom_items columns ─────────────────────────────────────────────────

        if not column_exists(conn, "bom_items", "price_source"):
            conn.execute(text(
                "ALTER TABLE bom_items ADD COLUMN price_source pricesource"
            ))
            migrations.append("bom_items.price_source (pricesource)")

        if not column_exists(conn, "bom_items", "price_status"):
            conn.execute(text(
                "ALTER TABLE bom_items "
                "ADD COLUMN price_status pricestatus DEFAULT 'NOT_FOUND'"
            ))
            migrations.append("bom_items.price_status (pricestatus, default NOT_FOUND)")

        # ── ai_suggestions columns ────────────────────────────────────────────

        if not column_exists(conn, "ai_suggestions", "original_ai_price"):
            conn.execute(text(
                "ALTER TABLE ai_suggestions ADD COLUMN original_ai_price DOUBLE PRECISION"
            ))
            migrations.append("ai_suggestions.original_ai_price (float)")

        if not column_exists(conn, "ai_suggestions", "source_url"):
            conn.execute(text(
                "ALTER TABLE ai_suggestions ADD COLUMN source_url VARCHAR(1024)"
            ))
            migrations.append("ai_suggestions.source_url (varchar 1024)")

        if not column_exists(conn, "ai_suggestions", "searched_at"):
            conn.execute(text(
                "ALTER TABLE ai_suggestions ADD COLUMN searched_at TIMESTAMPTZ"
            ))
            migrations.append("ai_suggestions.searched_at (timestamptz)")

    if migrations:
        print("[OK] Migration applied successfully:")
        for m in migrations:
            print(f"   + {m}")
    else:
        print("[OK] All columns already exist -- nothing to migrate.")


if __name__ == "__main__":
    run_migration()
