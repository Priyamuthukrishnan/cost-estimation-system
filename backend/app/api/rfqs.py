"""
app/api/rfqs.py
---------------
RFQ API endpoints.

Routes
------
GET  /api/rfqs          → paginated list of all RFQs
GET  /api/rfqs/{id}     → single RFQ detail
POST /api/rfqs          → create a new RFQ
"""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.rfq import RFQ, RFQStatus
from app.schemas.rfq import RFQCreate, RFQResponse, RFQListResponse

router = APIRouter(prefix="/api/rfqs", tags=["RFQs"])


# ── GET /api/rfqs ─────────────────────────────────────────────────────────────

@router.get(
    "",
    response_model=RFQListResponse,
    summary="List all RFQs",
    description="Returns a paginated list of all RFQs. Supports optional status filter.",
)
def list_rfqs(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status: pending | completed | reviewing | cancelled"),
    skip: int = Query(0, ge=0, description="Number of records to skip (offset)"),
    limit: int = Query(100, ge=1, le=500, description="Maximum number of records to return"),
    db: Session = Depends(get_db),
):
    """
    Fetch all RFQ records from the database.
    Previously this data came from mockData.js (mockRFQs array).
    Now served from Neon PostgreSQL via the 'rfqs' table.
    """
    query = db.query(RFQ)

    # Apply optional status filter
    if status_filter:
        try:
            status_enum = RFQStatus(status_filter.lower())
            query = query.filter(RFQ.status == status_enum)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status '{status_filter}'. Valid values: pending, reviewing, completed, cancelled",
            )

    total = query.count()
    items = query.order_by(RFQ.created_at.desc()).offset(skip).limit(limit).all()

    return RFQListResponse(total=total, items=items)


# ── GET /api/rfqs/{id} ────────────────────────────────────────────────────────

@router.get(
    "/{rfq_id}",
    response_model=RFQResponse,
    summary="Get RFQ by ID",
    description="Returns a single RFQ record by its UUID primary key.",
)
def get_rfq(
    rfq_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """
    Fetch a single RFQ by its UUID.
    Returns 404 if the RFQ does not exist.
    """
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"RFQ with id '{rfq_id}' not found.",
        )
    return rfq


# ── POST /api/rfqs ────────────────────────────────────────────────────────────

@router.post(
    "",
    response_model=RFQResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new RFQ",
)
def create_rfq(
    payload: RFQCreate,
    db: Session = Depends(get_db),
):
    """Create a new RFQ record and persist it to the database."""
    # Check for duplicate rfq_number
    existing = db.query(RFQ).filter(RFQ.rfq_number == payload.rfq_number).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"RFQ with number '{payload.rfq_number}' already exists.",
        )

    try:
        status_enum = RFQStatus(payload.status.lower())
    except ValueError:
        status_enum = RFQStatus.PENDING

    rfq = RFQ(
        rfq_number=payload.rfq_number,
        customer=payload.customer,
        status=status_enum,
        total_value=payload.total_value,
    )
    db.add(rfq)
    db.commit()
    db.refresh(rfq)
    return rfq
