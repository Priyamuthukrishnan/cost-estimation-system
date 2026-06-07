"""
app/api/bom_items.py
--------------------
BOM item API endpoints.

Routes
------
POST  /api/bom-items                    → create / upsert a BOM item
GET   /api/rfqs/{rfq_id}/bom-items      → list all BOM items for an RFQ
PATCH /api/bom-items/{item_id}/price    → manual price override (audit-safe)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.bom_item import BOMItem, ExtractionSource, PriceSource, PriceStatus
from app.models.rfq import RFQ
from app.schemas.bom_item import BOMItemCreate, BOMItemResponse
from app.services.price_intelligence import resolve_price
from app.models import AISuggestion, SuggestionStatus
from app.core.config import settings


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
        price_source=PriceSource.MANUAL if payload.unit_price is not None else None,
        price_status=PriceStatus.MANUAL_ENTERED if payload.unit_price is not None else PriceStatus.NOT_FOUND,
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


# ── PATCH /api/bom-items/{item_id}/price ──────────────────────────────────────


class PriceOverrideRequest(BaseModel):
    """Payload for a manual price override."""
    unit_price: float
    notes: Optional[str] = None


class PriceOverrideResponse(BaseModel):
    """Response after a successful price override."""
    id: uuid.UUID
    sku_code: str
    unit_price: float
    total_price: Optional[float]
    price_source: Optional[str]
    price_status: Optional[str]
    updated_at: datetime

    class Config:
        from_attributes = True


@router.patch(
    "/api/bom-items/{item_id}/price",
    response_model=PriceOverrideResponse,
    summary="Manually override BOM item price",
    description=(
        "Update the unit price for a BOM item with a manual override. "
        "Sets price_source=MANUAL and price_status=MANUAL_ENTERED. "
        "The original AI-suggested price (original_ai_price) stored in ai_suggestions "
        "is NEVER overwritten — full audit history is preserved."
    ),
)
def override_bom_item_price(
    item_id: uuid.UUID,
    payload: PriceOverrideRequest,
    db: Session = Depends(get_db),
):
    item = db.query(BOMItem).filter(BOMItem.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"BOM item '{item_id}' not found.",
        )

    item.unit_price   = payload.unit_price
    item.total_price  = item.quantity * payload.unit_price
    item.price_source = PriceSource.MANUAL
    item.price_status = PriceStatus.MANUAL_ENTERED
    item.updated_at   = datetime.now(timezone.utc)

    db.commit()
    db.refresh(item)

    return PriceOverrideResponse(
        id=item.id,
        sku_code=item.sku_code,
        unit_price=item.unit_price,
        total_price=item.total_price,
        price_source=item.price_source.value if item.price_source else None,
        price_status=item.price_status.value if item.price_status else None,
        updated_at=item.updated_at,
    )


# ── POST /api/bom-items/{item_id}/search-price ────────────────────────────────

@router.post(
    "/api/bom-items/{item_id}/search-price",
    response_model=dict,
    summary="Search AI price for a single BOM item",
)
def search_bom_item_price(
    item_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    item = db.query(BOMItem).filter(BOMItem.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"BOM item '{item_id}' not found.",
        )

    # Perform waterfall price lookup
    result = resolve_price(
        sku_code=item.sku_code,
        sku_name=None,
        description=item.description,
        supplier=None,
        extracted_price=None,
        db=db,
    )

    now = datetime.now(timezone.utc)
    suggestion_res = None

    if result.unit_price is not None:
        item.unit_price = result.unit_price
        item.total_price = item.quantity * result.unit_price
        item.price_source = result.price_source
        
        # If the price was found via AI (web search or Gemini fallback), mark as AI_SUGGESTED
        # and create/insert a pending suggestion record.
        # Otherwise if found via MASTER_DB, mark as FOUND.
        if result.price_source in (PriceSource.AI_WEB_SEARCH, PriceSource.GEMINI_FALLBACK):
            item.price_status = PriceStatus.AI_SUGGESTED
            item.ai_confidence = result.confidence_score

            # Create AI Suggestion record
            # Delete any existing pending suggestions for this item to avoid duplicates
            db.query(AISuggestion).filter(
                AISuggestion.bom_item_id == item.id,
                AISuggestion.status == SuggestionStatus.PENDING,
            ).delete()

            suggestion = AISuggestion(
                rfq_id=item.rfq_id,
                bom_item_id=item.id,
                suggested_sku=item.sku_code,
                suggested_description=item.description or item.sku_code,
                suggested_quantity=item.quantity,
                suggested_unit_price=result.unit_price,
                confidence_score=result.confidence_score,
                reasoning=result.reasoning,
                original_ai_price=result.unit_price,
                source_url=result.source_url,
                searched_at=result.searched_at or now,
                status=SuggestionStatus.PENDING,
                suggestion_type="PRICE_INTELLIGENCE",
            )
            db.add(suggestion)
            db.flush()
            suggestion_res = {
                "id": str(suggestion.id),
                "rfq_id": str(suggestion.rfq_id),
                "bom_item_id": str(suggestion.bom_item_id),
                "suggested_sku": suggestion.suggested_sku,
                "suggested_description": suggestion.suggested_description,
                "suggested_quantity": suggestion.suggested_quantity,
                "suggested_unit_price": suggestion.suggested_unit_price,
                "confidence_score": suggestion.confidence_score,
                "reasoning": suggestion.reasoning,
                "status": suggestion.status.value,
                "source_url": suggestion.source_url,
                "searched_at": suggestion.searched_at.isoformat() if suggestion.searched_at else None,
                "original_ai_price": suggestion.original_ai_price,
            }
        else:
            item.price_status = PriceStatus.FOUND
            item.ai_confidence = 100.0
    else:
        item.unit_price = None
        item.total_price = None
        item.price_source = None
        item.price_status = PriceStatus.NOT_FOUND

    item.updated_at = now
    db.commit()
    db.refresh(item)

    return {
        "bom_item": {
            "id": str(item.id),
            "rfq_id": str(item.rfq_id),
            "sku_code": item.sku_code,
            "description": item.description,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "total_price": item.total_price,
            "price_source": item.price_source.value if item.price_source else None,
            "price_status": item.price_status.value if item.price_status else None,
            "ai_confidence": item.ai_confidence,
            "source_type": item.source_type,
        },
        "suggestion": suggestion_res,
    }


# ── POST /api/rfqs/{rfq_id}/search-missing-prices ─────────────────────────────

@router.post(
    "/api/rfqs/{rfq_id}/search-missing-prices",
    response_model=dict,
    summary="Search missing prices in bulk for an RFQ",
)
def search_missing_prices(
    rfq_id: uuid.UUID,
    limit: int = 5,
    db: Session = Depends(get_db),
):
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"RFQ '{rfq_id}' not found.",
        )

    if limit > 10:
        limit = 10

    allow_zero = getattr(settings, "ALLOW_ZERO_PRICES", False)
    if allow_zero:
        items = db.query(BOMItem).filter(
            BOMItem.rfq_id == rfq_id,
            BOMItem.is_accepted == True,
            (BOMItem.unit_price == None) | (BOMItem.price_status == PriceStatus.NOT_FOUND)
        ).limit(limit).all()
    else:
        items = db.query(BOMItem).filter(
            BOMItem.rfq_id == rfq_id,
            BOMItem.is_accepted == True,
            (BOMItem.unit_price == None) | (BOMItem.price_status == PriceStatus.NOT_FOUND) | (BOMItem.unit_price == 0.0)
        ).limit(limit).all()

    now = datetime.now(timezone.utc)
    updated_items = []
    created_suggestions_count = 0
    resolved_count = 0

    for item in items:
        result = resolve_price(
            sku_code=item.sku_code,
            sku_name=None,
            description=item.description,
            supplier=None,
            extracted_price=None,
            db=db,
        )

        if result.unit_price is not None:
            resolved_count += 1
            item.unit_price = result.unit_price
            item.total_price = item.quantity * result.unit_price
            item.price_source = result.price_source
            
            if result.price_source in (PriceSource.AI_WEB_SEARCH, PriceSource.GEMINI_FALLBACK):
                item.price_status = PriceStatus.AI_SUGGESTED
                item.ai_confidence = result.confidence_score

                # Clear old pending suggestion
                db.query(AISuggestion).filter(
                    AISuggestion.bom_item_id == item.id,
                    AISuggestion.status == SuggestionStatus.PENDING,
                ).delete()

                suggestion = AISuggestion(
                    rfq_id=item.rfq_id,
                    bom_item_id=item.id,
                    suggested_sku=item.sku_code,
                    suggested_description=item.description or item.sku_code,
                    suggested_quantity=item.quantity,
                    suggested_unit_price=result.unit_price,
                    confidence_score=result.confidence_score,
                    reasoning=result.reasoning,
                    original_ai_price=result.unit_price,
                    source_url=result.source_url,
                    searched_at=result.searched_at or now,
                    status=SuggestionStatus.PENDING,
                    suggestion_type="PRICE_INTELLIGENCE",
                )
                db.add(suggestion)
                created_suggestions_count += 1
            else:
                item.price_status = PriceStatus.FOUND
                item.ai_confidence = 100.0
        else:
            item.unit_price = None
            item.total_price = None
            item.price_source = None
            item.price_status = PriceStatus.NOT_FOUND

        item.updated_at = now
        updated_items.append({
            "id": str(item.id),
            "sku_code": item.sku_code,
            "unit_price": item.unit_price,
            "price_source": item.price_source.value if item.price_source else None,
            "price_status": item.price_status.value if item.price_status else None,
        })

    db.commit()

    return {
        "rfq_id": str(rfq_id),
        "processed_count": len(items),
        "resolved_count": resolved_count,
        "created_suggestions_count": created_suggestions_count,
        "updated_items": updated_items,
    }
