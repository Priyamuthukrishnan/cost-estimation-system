"""
app/api/quotations.py
---------------------
Quotation summary endpoint.

Routes
------
GET  /api/rfqs/{rfq_id}/quotation   → fetch saved quotation summary for an RFQ
POST /api/rfqs/{rfq_id}/quotation   → create or update quotation summary for an RFQ
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.rfq import RFQ
from app.models.quotation_summary import QuotationSummary
from app.schemas.quotation import QuotationSummaryResponse

router = APIRouter(tags=["Quotations"])


# ── GET /api/rfqs/{rfq_id}/quotation ─────────────────────────────────────────

@router.get(
    "/api/rfqs/{rfq_id}/quotation",
    response_model=QuotationSummaryResponse,
    summary="Get quotation summary for an RFQ",
    description=(
        "Returns the saved cost breakdown (material, transport, opex, total, etc.) "
        "for the specified RFQ. Returns 404 if no quotation has been generated yet."
    ),
)
def get_quotation(
    rfq_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """
    Fetch the QuotationSummary row for a given RFQ from Neon PostgreSQL.
    Previously CompletedDetails.jsx used hardcoded cost figures.
    Now all costs are served from the 'quotation_summaries' table.
    """
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"RFQ '{rfq_id}' not found.",
        )

    quotation = (
        db.query(QuotationSummary)
        .filter(QuotationSummary.rfq_id == rfq_id)
        .first()
    )
    if not quotation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No quotation summary found for RFQ '{rfq_id}'.",
        )

    return quotation


# ── POST /api/rfqs/{rfq_id}/quotation ────────────────────────────────────────

@router.post(
    "/api/rfqs/{rfq_id}/quotation",
    response_model=QuotationSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create or update quotation summary",
    description="Saves (or overwrites) the cost breakdown for the specified RFQ.",
)
def upsert_quotation(
    rfq_id: uuid.UUID,
    payload: QuotationSummaryResponse,
    db: Session = Depends(get_db),
):
    """
    Create or replace the quotation summary for an RFQ.
    Called by the frontend after the user finalises all cost entries
    on the Extraction page and clicks Proceed.
    """
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"RFQ '{rfq_id}' not found.",
        )

    # Check for existing record (upsert logic)
    existing = (
        db.query(QuotationSummary)
        .filter(QuotationSummary.rfq_id == rfq_id)
        .first()
    )

    if existing:
        # Update all fields from payload
        for field, value in payload.model_dump(exclude={"id", "rfq_id", "generated_at"}).items():
            setattr(existing, field, value)
        db.commit()
        db.refresh(existing)
        return existing
    else:
        new_summary = QuotationSummary(
            rfq_id=rfq_id,
            material_cost=payload.material_cost,
            ai_suggested_cost=payload.ai_suggested_cost,
            transportation_cost=payload.transportation_cost,
            consumable_cost=payload.consumable_cost,
            on_demand_cost=payload.on_demand_cost,
            long_term_cost=payload.long_term_cost,
            facility_cost=payload.facility_cost,
            opex_cost=payload.opex_cost,
            compute_cost=payload.compute_cost,
            labour_cost=payload.labour_cost,
            process_cost=payload.process_cost,
            total_cost=payload.total_cost,
            currency=payload.currency,
            version=payload.version,
            notes=payload.notes,
        )
        db.add(new_summary)
        db.commit()
        db.refresh(new_summary)
        return new_summary
