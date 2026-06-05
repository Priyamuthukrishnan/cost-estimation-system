"""
app/schemas/rfq.py
------------------
Pydantic v2 schemas for the RFQ entity.

Used by FastAPI to validate and serialize API request/response bodies.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


# ── Shared base ───────────────────────────────────────────────────────────────

class RFQBase(BaseModel):
    rfq_number: str
    customer: str
    status: str
    total_value: Optional[float] = None


# ── Create (inbound) ─────────────────────────────────────────────────────────

class RFQCreate(RFQBase):
    pass


# ── Response (outbound) ───────────────────────────────────────────────────────

class RFQResponse(RFQBase):
    """Full RFQ row returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class RFQListResponse(BaseModel):
    """Paginated list wrapper for RFQ rows."""

    total: int
    items: list[RFQResponse]
