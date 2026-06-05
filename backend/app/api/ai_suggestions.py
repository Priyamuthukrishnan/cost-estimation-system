"""
app/api/ai_suggestions.py
------------------------
API routes for AI-generated suggestions associated with RFQs.
"""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models import AISuggestion
from app.schemas.ai_suggestion import AISuggestionResponse

router = APIRouter()


@router.get(
    "/api/rfqs/{rfq_id}/ai-suggestions",
    response_model=List[AISuggestionResponse],
    summary="List AI suggestions for an RFQ",
)
def list_ai_suggestions(rfq_id: str, db: Session = Depends(get_db)):
    result = db.execute(
        select(AISuggestion).where(AISuggestion.rfq_id == rfq_id)
    )
    suggestions = result.scalars().all()
    return suggestions
