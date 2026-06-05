"""
app/api/bom_items.py
--------------------
BOM item API endpoints.

Routes
------
POST /api/bom-items                  → create / upsert a BOM item
GET  /api/rfqs/{rfq_id}/bom-items    → list all BOM items for an RFQ
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.bom_item import BOMItem, ExtractionSource
from app.models.rfq import RFQ
from app.schemas.bom_item import BOMItemCreate, BOMItemResponse

router = APIRouter(tags=["BOM Items"])


# ── POST /api/bom-items ───────────────────────────────────────────────────────

@router.post(
    "/api/bom-items",
    response_model=BOMItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a BOM item",
    description="Adds a single extracted BOM line item to the database for a given RFQ.",
)
def create_bom_item(
    payload: BOMItemCreate,
    db: Session = Depends(get_db),
):
    """
    Persist a BOM item extracted by OCR, AI, or entered manually.
    Previously these were stored only in React state (initialExtractedItems from mockData.js).
    Now persisted to the 'bom_items' table in Neon PostgreSQL.
    """
    # Verify parent RFQ exists
    rfq = db.query(RFQ).filter(RFQ.id == payload.rfq_id).first()
    if not rfq:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"RFQ '{payload.rfq_id}' not found.",
        )

    try:
        source_enum = ExtractionSource(payload.extraction_source.lower())
    except ValueError:
        source_enum = ExtractionSource.MANUAL

    # Auto-compute total_price if not provided
    total = payload.total_price
    if total is None and payload.unit_price is not None:
        total = payload.quantity * payload.unit_price

    item = BOMItem(
        rfq_id=payload.rfq_id,
        sku_code=payload.sku_code,
        description=payload.description,
        quantity=payload.quantity,
        unit_price=payload.unit_price,
        total_price=total,
        extraction_source=source_enum,
        ai_confidence=payload.ai_confidence,
        is_accepted=payload.is_accepted,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


# ── GET /api/rfqs/{rfq_id}/bom-items ─────────────────────────────────────────

@router.get(
    "/api/rfqs/{rfq_id}/bom-items",
    response_model=list[BOMItemResponse],
    summary="List BOM items for an RFQ",
    description="Returns all BOM items belonging to the specified RFQ.",
)
def list_bom_items(
    rfq_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """
    Fetch all BOM items for a given RFQ from the database.
    Previously the frontend used initialExtractedItems from mockData.js.
    Now data comes from the 'bom_items' table in Neon PostgreSQL.
    """
    # Verify parent RFQ exists
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"RFQ '{rfq_id}' not found.",
        )

    items = (
        db.query(BOMItem)
        .filter(BOMItem.rfq_id == rfq_id, BOMItem.is_accepted == True)
        .order_by(BOMItem.created_at.asc())
        .all()
    )
    return items
