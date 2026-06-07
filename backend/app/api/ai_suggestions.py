"""
app/api/ai_suggestions.py
-------------------------
API routes for AI-generated price suggestions.

Routes
------
GET   /api/rfqs/{rfq_id}/ai-suggestions          → list suggestions for an RFQ
PATCH /api/ai-suggestions/{suggestion_id}/accept  → user accepts AI price
PATCH /api/ai-suggestions/{suggestion_id}/reject  → user rejects AI price
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models import AISuggestion, SuggestionStatus
from app.models.bom_item import BOMItem, PriceStatus
from app.schemas.ai_suggestion import AISuggestionResponse

router = APIRouter()


# ── GET /api/rfqs/{rfq_id}/ai-suggestions ─────────────────────────────────────

@router.get(
    "/api/rfqs/{rfq_id}/ai-suggestions",
    response_model=List[AISuggestionResponse],
    summary="List AI price suggestions for an RFQ",
    description="Returns all AI-generated price suggestions for BOM items in the given RFQ.",
)
def list_ai_suggestions(rfq_id: str, db: Session = Depends(get_db)):
    result = db.execute(
        select(AISuggestion).where(AISuggestion.rfq_id == rfq_id)
        .order_by(AISuggestion.created_at.asc())
    )
    suggestions = result.scalars().all()
    return suggestions


# ── PATCH /api/ai-suggestions/{suggestion_id}/accept ──────────────────────────

@router.patch(
    "/api/ai-suggestions/{suggestion_id}/accept",
    response_model=AISuggestionResponse,
    summary="Accept AI price suggestion",
    description=(
        "User accepts the AI-suggested price. "
        "The BOM item's price_status is updated to FOUND and the AI price is confirmed. "
        "original_ai_price in the suggestion record is never modified."
    ),
)
def accept_ai_suggestion(
    suggestion_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    suggestion = db.query(AISuggestion).filter(AISuggestion.id == suggestion_id).first()
    if not suggestion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"AI suggestion '{suggestion_id}' not found.",
        )

    now = datetime.now(timezone.utc)
    suggestion.status      = SuggestionStatus.ACCEPTED
    suggestion.reviewed_at = now

    # Confirm the price on the parent BOM item
    if suggestion.bom_item_id:
        bom_item = db.query(BOMItem).filter(BOMItem.id == suggestion.bom_item_id).first()
        if bom_item:
            bom_item.unit_price  = suggestion.suggested_unit_price
            bom_item.total_price = (
                (bom_item.quantity * suggestion.suggested_unit_price)
                if suggestion.suggested_unit_price is not None
                else None
            )
            bom_item.price_status = PriceStatus.FOUND
            bom_item.updated_at   = now

    db.commit()
    db.refresh(suggestion)
    return suggestion


# ── PATCH /api/ai-suggestions/{suggestion_id}/reject ──────────────────────────

@router.patch(
    "/api/ai-suggestions/{suggestion_id}/reject",
    response_model=AISuggestionResponse,
    summary="Reject AI price suggestion",
    description=(
        "User rejects the AI-suggested price. "
        "The BOM item's price_status is reset to NOT_FOUND so the user can enter a manual price. "
        "The original_ai_price in the suggestion record is preserved for audit purposes."
    ),
)
def reject_ai_suggestion(
    suggestion_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    suggestion = db.query(AISuggestion).filter(AISuggestion.id == suggestion_id).first()
    if not suggestion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"AI suggestion '{suggestion_id}' not found.",
        )

    now = datetime.now(timezone.utc)
    suggestion.status      = SuggestionStatus.REJECTED
    suggestion.reviewed_at = now

    # Clear the pending AI price from the BOM item so the user can enter manually
    if suggestion.bom_item_id:
        bom_item = db.query(BOMItem).filter(BOMItem.id == suggestion.bom_item_id).first()
        if bom_item:
            bom_item.unit_price   = None
            bom_item.total_price  = None
            bom_item.price_status = PriceStatus.NOT_FOUND
            bom_item.updated_at   = now

    db.commit()
    db.refresh(suggestion)
    return suggestion
