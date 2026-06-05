"""
bom_pricelist.py
----------------
Standalone script that reads backend/uploads/BOM-660.xlsx and upserts all BOM
parts into the `sku_master` (price list) table in Neon PostgreSQL.

What it does
------------
1. Reads BOM-660.xlsx with pandas.
2. Cleans empty rows and normalises column names.
3. For each row:
   - If PART NUMBER already exists in sku_master → UPDATE descriptive fields
     (sku_name, description, notes).
     Does NOT overwrite standard_price when the existing row is manual or confirmed.
   - If PART NUMBER is new → INSERT price from spreadsheet if present,
     otherwise price_status = "PRICE_MISSING" and price_source = "BOM_UPLOAD".
4. Prints a full summary.

Excel column mapping
--------------------
  PART NUMBER      → sku_code        (unique key)
  DESCRIPTION      → sku_name, description
  SUPPLIER         → notes
  PRICE/EACH ($)   → standard_price

Usage
-----
    # From backend/ with venv activated:
    python bom_pricelist.py
"""

import sys
import os
from pathlib import Path

# ── UTF-8 output on Windows terminals ────────────────────────────────────────
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# ── Ensure backend/ is on sys.path so `app.*` imports work ───────────────────
BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

# ── Imports ───────────────────────────────────────────────────────────────────
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import engine, SessionLocal
from app.models.sku_master import SKUMaster  # noqa: F401 — needed for metadata
import app.models  # noqa: F401 — registers ALL models with Base.metadata

# ── Constants ─────────────────────────────────────────────────────────────────
EXCEL_PATH = BACKEND_DIR / "uploads" / "BOM-660.xlsx"

# Column names expected in the Excel file
COL_PART_NUMBER = "PART NUMBER"
COL_DESCRIPTION = "DESCRIPTION"
COL_SUPPLIER    = "SUPPLIER"
COL_PRICE       = "PRICE/EACH ($)"

REQUIRED_COLS = [COL_PART_NUMBER, COL_DESCRIPTION, COL_SUPPLIER, COL_PRICE]


# ── Helpers ───────────────────────────────────────────────────────────────────

def clean_str(value) -> str | None:
    """Convert a cell value to a clean string, or None if empty."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    s = str(value).strip()
    return s if s and s.lower() not in ("-", "n/a", "none", "nan") else None


def clean_float(value) -> float | None:
    """Convert a cell value to float, or None if empty/invalid."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


# ── Main logic ────────────────────────────────────────────────────────────────

def load_excel() -> pd.DataFrame:
    """Read and validate the BOM-660.xlsx file."""
    if not EXCEL_PATH.exists():
        print(f"\n[ERROR]  File not found: {EXCEL_PATH}")
        print("         Please place BOM-660.xlsx in backend/uploads/ and try again.")
        sys.exit(1)

    print(f"\n[...] Reading {EXCEL_PATH} ...")
    df = pd.read_excel(EXCEL_PATH, engine="openpyxl")

    # Normalise column names: strip whitespace and uppercase
    df.columns = [str(c).strip().upper() for c in df.columns]

    # Validate required columns
    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        print(f"\n[ERROR]  Missing required columns: {missing}")
        print(f"         Found columns: {list(df.columns)}")
        sys.exit(1)

    # Drop rows where PART NUMBER is empty (header continuation rows etc.)
    before = len(df)
    df = df[df[COL_PART_NUMBER].notna()].copy()
    df = df[df[COL_PART_NUMBER].astype(str).str.strip() != ""].copy()
    after = len(df)

    print(f"[OK]  Loaded {before} raw rows → {after} clean rows after removing blanks.\n")
    return df


BATCH_SIZE = 50   # commit every N rows

def upsert_sku_master(db: Session, df: pd.DataFrame) -> dict:
    """
    Insert or update rows in sku_master from the DataFrame, one row at a time.

    Each new row is flushed immediately (one INSERT per row) then committed
    every BATCH_SIZE rows so we stay well clear of any parameter limits.

    Returns a summary dict with counts.
    """
    counters = {
        "total_read"     : len(df),
        "inserted"       : 0,
        "updated"        : 0,
        "skipped"        : 0,
        "price_missing"  : 0,
    }

    now = datetime.now(timezone.utc)
    since_commit = 0

    for _, row in df.iterrows():
        sku_code = clean_str(row.get(COL_PART_NUMBER))
        if not sku_code:
            counters["skipped"] += 1
            continue

        sku_name       = clean_str(row.get(COL_DESCRIPTION))
        description    = clean_str(row.get(COL_DESCRIPTION))
        supplier       = clean_str(row.get(COL_SUPPLIER))
        standard_price = clean_float(row.get(COL_PRICE))

        # ── Check if this SKU already exists ──────────────────────────────────
        existing: SKUMaster | None = (
            db.query(SKUMaster)
            .filter(SKUMaster.sku_code == sku_code)
            .first()
        )

        if existing:
            # UPDATE descriptive fields; preserve manual/confirmed prices.
            existing.sku_name    = sku_name
            existing.description = description
            if supplier is not None:
                existing.notes = supplier

            if existing.price_source == "BOM_UPLOAD" and existing.price_status != "CONFIRMED":
                existing.standard_price = standard_price
                existing.price_source   = "BOM_UPLOAD"
                existing.price_status   = "CONFIRMED" if standard_price is not None else "PRICE_MISSING"

            existing.updated_at = now
            counters["updated"] += 1

        else:
            new_sku = SKUMaster(
                sku_code       = sku_code,
                sku_name       = sku_name,
                description    = description,
                notes          = supplier,
                standard_price = standard_price,
                price_source   = "BOM_UPLOAD",
                price_status   = "CONFIRMED" if standard_price is not None else "PRICE_MISSING",
                is_active      = True,
                created_at     = now,
                updated_at     = now,
            )
            db.add(new_sku)
            db.flush()           # emit ONE INSERT for this row immediately
            counters["inserted"] += 1
            if standard_price is None:
                counters["price_missing"] += 1

        since_commit += 1

        # Commit periodically so we keep transactions small
        if since_commit >= BATCH_SIZE:
            db.commit()
            since_commit = 0
            done = counters["inserted"] + counters["updated"]
            print(f"    ... {done}/{counters['total_read']} rows done", end="\r")

    if since_commit > 0:
        db.commit()

    print()   # clear the \r progress line
    return counters


def print_summary(counters: dict) -> None:
    width = 50
    print("=" * width)
    print("  BoM Price List Import — Summary")
    print("=" * width)
    print(f"  Total rows read        : {counters['total_read']}")
    print(f"  Rows inserted          : {counters['inserted']}")
    print(f"  Rows updated           : {counters['updated']}")
    print(f"  Rows skipped (no SKU)  : {counters['skipped']}")
    print(f"  Prices missing (NULL)  : {counters['price_missing']}")
    print("=" * width)
    print()
    if counters["price_missing"] > 0:
        print(f"  [NOTICE] {counters['price_missing']} parts have no price.")
        print("           Run the Gemini price suggestion step to fill them in.")
    print()


def run() -> None:
    print("=" * 50)
    print("  RFQ Cost Estimation — BoM Price List Importer")
    print("=" * 50)

    # 1. Verify DB connectivity
    print("\n[...] Connecting to Neon PostgreSQL ...")
    try:
        from app.db.database import check_db_connection
        check_db_connection()
        print("[OK]  Database connected.\n")
    except Exception as exc:
        print(f"[ERROR]  Cannot connect to database:\n  {exc}")
        sys.exit(1)

    # 2. Load Excel
    df = load_excel()

    # 3. Upsert into sku_master
    print("[...] Upserting into sku_master table ...")
    db: Session = SessionLocal()
    try:
        counters = upsert_sku_master(db, df)
    except Exception as exc:
        db.rollback()
        print(f"\n[ERROR]  Database write failed:\n  {exc}")
        raise
    finally:
        db.close()

    print("[OK]  Upsert complete.\n")

    # 4. Print summary
    print_summary(counters)


if __name__ == "__main__":
    run()
