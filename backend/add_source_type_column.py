"""
add_source_type_column.py
-------------------------
Standalone migration script - adds source_type, original_bom_qty,
and original_cad_qty to the bom_items table, and suggestion_type
to the ai_suggestions table.

Run from the backend/ directory:
    python add_source_type_column.py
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


def run_migration():
    engine = create_engine(settings.DATABASE_URL)
    migrations = []

    with engine.begin() as conn:
        # ── bom_items columns ─────────────────────────────────────────────────
        if not column_exists(conn, "bom_items", "source_type"):
            conn.execute(text(
                "ALTER TABLE bom_items ADD COLUMN source_type VARCHAR(50)"
            ))
            migrations.append("bom_items.source_type (VARCHAR(50))")

        if not column_exists(conn, "bom_items", "original_bom_qty"):
            conn.execute(text(
                "ALTER TABLE bom_items ADD COLUMN original_bom_qty DOUBLE PRECISION"
            ))
            migrations.append("bom_items.original_bom_qty (DOUBLE PRECISION)")

        if not column_exists(conn, "bom_items", "original_cad_qty"):
            conn.execute(text(
                "ALTER TABLE bom_items ADD COLUMN original_cad_qty DOUBLE PRECISION"
            ))
            migrations.append("bom_items.original_cad_qty (DOUBLE PRECISION)")

        # ── ai_suggestions columns ────────────────────────────────────────────
        if not column_exists(conn, "ai_suggestions", "suggestion_type"):
            conn.execute(text(
                "ALTER TABLE ai_suggestions ADD COLUMN suggestion_type VARCHAR(50)"
            ))
            migrations.append("ai_suggestions.suggestion_type (VARCHAR(50))")

    if migrations:
        print("[OK] Migration applied successfully:")
        for m in migrations:
            print(f"   + {m}")
    else:
        print("[OK] All columns already exist -- nothing to migrate.")

    # ── suggestionstatus enum migration ─────────────────────────────────────
    if "postgresql" in settings.DATABASE_URL.lower():
        try:
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
                conn.execute(text("ALTER TYPE suggestionstatus ADD VALUE IF NOT EXISTS 'AUTO_APPLIED'"))
                conn.execute(text("ALTER TYPE rfqstatus ADD VALUE IF NOT EXISTS 'approved'"))
            print("[OK] Enum types updated with new values (if not already present).")
        except Exception as exc:
            print(f"[WARNING] enum migration skipped/failed: {exc}")


if __name__ == "__main__":
    run_migration()
