"""
app/schemas/sku_master.py
-------------------------
Pydantic v2 schemas for the SKU Master catalogue.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class SKUMasterResponse(BaseModel):
    """SKU catalogue row returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sku_code: str
    description: str
    category: Optional[str] = None
    unit_of_measure: str
    standard_price: Optional[float] = None
    currency: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
