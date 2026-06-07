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

import csv
import io
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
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


# ── GET /api/rfqs/{rfq_id}/download ───────────────────────────────────────────

@router.get(
    "/{rfq_id}/download",
    summary="Download RFQ quotation as CSV",
    description="Downloads the approved RFQ quotation summary and items list as a CSV file.",
)
def download_quotation(
    rfq_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """
    Generate and stream a CSV file containing the RFQ details, BOM items,
    and quotation summary. Download is restricted to APPROVED RFQs.
    """
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
    if not rfq:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"RFQ with id '{rfq_id}' not found.",
        )

    # Rules: Download should work only if quotation status is APPROVED
    if rfq.status != RFQStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Quotation must be approved before download.",
        )

    q = rfq.quotation_summary

    rfq_num = rfq.rfq_number
    customer = rfq.customer
    status_str = rfq.status.value.upper()
    generated_date = q.generated_at.strftime("%Y-%m-%d %H:%M:%S") if q else datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    # Item Section Rows
    items = [item for item in rfq.bom_items if item.is_accepted]

    # Create CSV string buffer
    output = io.StringIO()
    writer = csv.writer(output)

    # 1. Header Section
    writer.writerow(["RFQ Number", rfq_num])
    writer.writerow(["Customer", customer])
    writer.writerow(["Quotation Status", status_str])
    writer.writerow(["Generated Date", generated_date])
    writer.writerow([])

    # 2. Item Section Columns
    writer.writerow([
        "SKU",
        "Description",
        "Quantity",
        "Unit Price",
        "Line Total",
        "Price Source",
        "Source Type",
        "AI Indicator"
    ])

    for item in items:
        qty = item.quantity or 0.0
        price = item.unit_price or 0.0
        line_total = qty * price
        price_src = item.price_source.value if item.price_source else "NOT_FOUND"
        source_type_val = item.source_type or "None"

        # AI Indicator values: AI Suggested, AI Added, RECONCILED, MANUAL, MASTER_DB
        if item.source_type == "RECONCILED":
            ai_indicator = "RECONCILED"
        elif item.source_type == "AI_ADDED":
            ai_indicator = "AI Added"
        elif (
            item.source_type in {"AI_CAD_SUGGESTED", "AI_SUGGESTED"} or
            item.price_status == "AI_SUGGESTED" or
            (item.price_source and item.price_source.value in {"AI_WEB_SEARCH", "GEMINI_FALLBACK"})
        ):
            ai_indicator = "AI Suggested"
        elif item.price_source and item.price_source.value == "MASTER_DB":
            ai_indicator = "MASTER_DB"
        else:
            ai_indicator = "MANUAL"

        writer.writerow([
            item.sku_code,
            item.description or "",
            qty,
            price,
            line_total,
            price_src,
            source_type_val,
            ai_indicator
        ])

    writer.writerow([])

    # 3. Summary Section
    material_cost = q.material_cost if q else 0.0
    transportation_cost = q.transportation_cost if q else 0.0
    consumable_cost = q.consumable_cost if q else 0.0
    acquisition_cost = transportation_cost + consumable_cost

    on_demand_cost = q.on_demand_cost if q else 0.0
    long_term_cost = q.long_term_cost if q else 0.0
    facility_cost = q.facility_cost if q else 0.0

    opex_cost = q.opex_cost if q else 0.0
    compute_cost = q.compute_cost if q else 0.0
    labour_cost = q.labour_cost if q else 0.0
    process_cost = q.process_cost if q else 0.0

    bordered_cost = 0.0

    grand_total = (
        material_cost +
        acquisition_cost +
        on_demand_cost +
        long_term_cost +
        facility_cost +
        opex_cost +
        compute_cost +
        bordered_cost +
        labour_cost +
        process_cost
    )

    writer.writerow(["Summary", "Cost (INR)"])
    writer.writerow(["Purchase Component", material_cost])
    writer.writerow(["Acquisition Cost", acquisition_cost])
    writer.writerow(["On-Demand SF", on_demand_cost])
    writer.writerow(["Long-Term SF", long_term_cost])
    writer.writerow(["Faculty Cost", facility_cost])
    writer.writerow(["Opex", opex_cost])
    writer.writerow(["Compute", compute_cost])
    writer.writerow(["Bordered Cost", bordered_cost])
    writer.writerow(["Labour Cost", labour_cost])
    writer.writerow(["Process Cost", process_cost])
    writer.writerow(["Grand Total", grand_total])

    output.seek(0)
    filename = f"quotation_{rfq_num}.csv"
    headers = {
        "Content-Disposition": f"attachment; filename={filename}"
    }

    return StreamingResponse(
        io.StringIO(output.getvalue()),
        media_type="text/csv",
        headers=headers,
    )


# ──────────────────────────────────────────────────────────────────────────────
# INTEGRATION TESTING / VALIDATION PROCEDURE (Reference Comment)
# ──────────────────────────────────────────────────────────────────────────────
# This endpoint and the frontend flow can be verified by running the following
# steps in a python shell or via HTTP client requests:
#
# 1. Start the FastAPI backend:
#    uvicorn main:app --reload
#
# 2. To test the validation logic programmatically (e.g., using the FastAPI TestClient),
#    you can execute the following Python code snippet in a python interactive terminal or scratch script:
#
#    ```python
#    from fastapi.testclient import TestClient
#    from main import app
#    from app.db.database import SessionLocal
#    from app.models import RFQ
#    from app.models.rfq import RFQStatus
#
#    client = TestClient(app)
#    db = SessionLocal()
#
#    # Create a temporary RFQ in PENDING status
#    rfq = RFQ(rfq_number="TEST-CSV-VALIDATION", customer="Test Customer Inc.", status=RFQStatus.PENDING)
#    db.add(rfq)
#    db.commit()
#    db.refresh(rfq)
#
#    try:
#        # Test 1: Download should fail for unapproved RFQ (returns 403)
#        response = client.get(f"/api/rfqs/{rfq.id}/download")
#        print("Test 1 (PENDING status download) Status Code:", response.status_code)
#        assert response.status_code == 403
#        assert response.json()["detail"] == "Quotation must be approved before download."
#        print("Test 1 passed successfully!")
#
#        # Test 2: Update RFQ status to APPROVED and try again
#        rfq.status = RFQStatus.APPROVED
#        db.commit()
#        response = client.get(f"/api/rfqs/{rfq.id}/download")
#        print("Test 2 (APPROVED status download) Status Code:", response.status_code)
#        assert response.status_code == 200
#        assert "content-disposition" in response.headers
#        assert "TEST-CSV-VALIDATION" in response.headers["content-disposition"]
#        print("Test 2 passed successfully!")
#
#    finally:
#        # Clean up database
#        db.delete(rfq)
#        db.commit()
#        db.close()
#    ```

