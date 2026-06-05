"""
app/api/sku_prices.py
---------------------
SKU Master price list endpoint.

Routes
------
GET /api/sku-prices   → full active SKU catalogue with standard prices
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.sku_master import SKUMaster
from app.schemas.sku_master import SKUMasterResponse

router = APIRouter(tags=["SKU Prices"])


# ── GET /api/sku-prices ───────────────────────────────────────────────────────

@router.get(
    "/api/sku-prices",
    response_model=list[SKUMasterResponse],
    summary="List SKU master prices",
    description=(
        "Returns all active SKU entries from the master catalogue. "
        "Used by the Extraction page to look up unit prices during cost estimation."
    ),
)
def list_sku_prices(
    category: str | None = Query(None, description="Filter by product category"),
    active_only: bool = Query(True, description="Return only active SKUs"),
    db: Session = Depends(get_db),
):
    """
    Fetch SKU price list from the 'sku_master' table in Neon PostgreSQL.
    Previously SKU prices were embedded in mock BOM items (initialExtractedItems).
    Now served from the database so prices are centrally managed.
    """
    query = db.query(SKUMaster)

    if active_only:
        query = query.filter(SKUMaster.is_active == True)

    if category:
        query = query.filter(SKUMaster.category.ilike(f"%{category}%"))

    return query.order_by(SKUMaster.sku_code.asc()).all()
