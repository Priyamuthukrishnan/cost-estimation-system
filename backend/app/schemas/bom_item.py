"""
app/schemas/bom_item.py
-----------------------
Pydantic v2 schemas for BOM item creation and API responses.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class BOMItemBase(BaseModel):
    sku_code: str
    description: Optional[str] = None
    quantity: float = 1.0
    unit_price: Optional[float] = None
    total_price: Optional[float] = None
    extraction_source: str = "manual"
    ai_confidence: Optional[float] = None
    is_accepted: bool = True
    source_type: Optional[str] = None
    original_bom_qty: Optional[float] = None
    original_cad_qty: Optional[float] = None
    confidence_score: Optional[float] = None
    source_url: Optional[str] = None


class BOMItemCreate(BOMItemBase):
    """Payload expected when POST /api/bom-items is called."""
    rfq_id: uuid.UUID


class BOMItemResponse(BOMItemBase):
    """Single BOM item row returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rfq_id: uuid.UUID
    price_source: Optional[str] = None
    price_status: Optional[str] = None
    created_at: datetime
    updated_at: datetime
