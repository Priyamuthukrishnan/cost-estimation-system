"""
app/schemas/quotation.py
------------------------
Pydantic v2 schemas for the QuotationSummary entity.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class QuotationSummaryCreate(BaseModel):
    """Payload accepted by POST /api/rfqs/{rfq_id}/quotation.
    Contains only user-supplied cost fields — DB-generated keys are excluded.
    """

    # Material costs
    material_cost: float = 0.0
    ai_suggested_cost: float = 0.0
    transportation_cost: float = 0.0
    consumable_cost: float = 0.0

    # Purchase component costs
    on_demand_cost: float = 0.0
    long_term_cost: float = 0.0
    facility_cost: float = 0.0

    # Operating expenses
    opex_cost: float = 0.0
    compute_cost: float = 0.0
    labour_cost: float = 0.0
    process_cost: float = 0.0

    # Grand total
    total_cost: float = 0.0

    currency: str = "INR"
    version: str = "1.0"
    notes: Optional[str] = None


class QuotationSummaryResponse(BaseModel):
    """Full cost breakdown for a completed RFQ."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rfq_id: uuid.UUID

    # Material costs
    material_cost: float
    ai_suggested_cost: float
    transportation_cost: float
    consumable_cost: float

    # Purchase component costs
    on_demand_cost: float
    long_term_cost: float
    facility_cost: float

    # Operating expenses
    opex_cost: float
    compute_cost: float
    labour_cost: float
    process_cost: float

    # Grand total
    total_cost: float

    currency: str
    version: str
    notes: Optional[str] = None
    generated_at: datetime
    updated_at: datetime
