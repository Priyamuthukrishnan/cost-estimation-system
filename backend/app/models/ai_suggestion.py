"""
app/models/ai_suggestion.py
----------------------------
ORM model for AI-generated line-item suggestions.
Each suggestion is linked to both the parent RFQ and the specific BOM item
it proposes to supplement / replace.

Audit fields (searched_at, source_url, original_ai_price) are immutable once
written — manual price overrides are stored on BOMItem, never here.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Float, Boolean, Text, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum

from app.db.database import Base


class SuggestionStatus(str, enum.Enum):
    PENDING  = "pending"   # awaiting user review
    ACCEPTED = "accepted"  # user accepted → merged into BOM
    REJECTED = "rejected"  # user rejected → excluded from totals
    EDITED   = "edited"    # user accepted with modifications
    AUTO_APPLIED = "AUTO_APPLIED"


class AISuggestion(Base):
    """
    A single AI-generated price recommendation for a BOM item.

    Audit trail:
    - original_ai_price  — the price the AI first suggested (never overwritten)
    - searched_at        — when the web search / AI call was made
    - source_url         — real URL from Serper web search results (null for Gemini-only)
    - confidence_score   — 0–100 guide for UI highlighting
    """
    __tablename__ = "ai_suggestions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)

    # ── Foreign keys ──────────────────────────────────────────────────────────
    rfq_id = Column(
        UUID(as_uuid=True),
        ForeignKey("rfqs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    bom_item_id = Column(
        UUID(as_uuid=True),
        ForeignKey("bom_items.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="BOM item this suggestion relates to (null = new item proposal)",
    )

    # ── Suggestion payload ────────────────────────────────────────────────────
    suggested_sku         = Column(String(100), nullable=False)
    suggested_description = Column(String(512), nullable=True)
    suggested_quantity    = Column(Float, nullable=True)
    suggested_unit_price  = Column(Float, nullable=True)
    confidence_score      = Column(Float, nullable=False,
                                   comment="AI confidence 0.0 – 100.0")
    reasoning             = Column(Text,  nullable=True,
                                   comment="Human-readable AI reasoning / explanation")

    # ── Audit trail (immutable after creation) ────────────────────────────────
    original_ai_price = Column(
        Float, nullable=True,
        comment="The AI-suggested price at the time of search — never overwritten by manual edits",
    )
    source_url = Column(
        String(1024), nullable=True,
        comment="Real URL from Serper web search results; null when Gemini-only fallback was used",
    )
    searched_at = Column(
        DateTime(timezone=True), nullable=True,
        comment="Timestamp of the web search / AI call that produced this suggestion",
    )

    # ── Review ────────────────────────────────────────────────────────────────
    status        = Column(SAEnum(SuggestionStatus), nullable=False,
                           default=SuggestionStatus.PENDING)
    reviewed_at   = Column(DateTime(timezone=True), nullable=True)
    suggestion_type = Column(
        String(50),
        nullable=True,
        comment="Type of suggestion (e.g. PRICE_INTELLIGENCE, QUANTITY_RECONCILIATION, PART_MERGING, PART_ADDITION)",
    )

    # ── Timestamps ────────────────────────────────────────────────────────────
    created_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc), nullable=False)

    # ── Relationships ─────────────────────────────────────────────────────────
    rfq      = relationship("RFQ",     back_populates="ai_suggestions")
    bom_item = relationship("BOMItem", back_populates="ai_suggestions")

    def __repr__(self) -> str:
        return (
            f"<AISuggestion id={self.id} sku={self.suggested_sku} "
            f"price={self.suggested_unit_price} confidence={self.confidence_score} "
            f"status={self.status}>"
        )
