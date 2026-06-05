"""
app/schemas/ai_suggestion.py
----------------------------
Pydantic schema for AI suggestions returned by the backend API.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class AISuggestionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rfq_id: uuid.UUID
    bom_item_id: Optional[uuid.UUID] = None
    suggested_sku: str
    suggested_description: Optional[str] = None
    suggested_quantity: Optional[float] = None
    suggested_unit_price: Optional[float] = None
    confidence_score: float
    reasoning: Optional[str] = None
    status: str
    created_at: datetime
