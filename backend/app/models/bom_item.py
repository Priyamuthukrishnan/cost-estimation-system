"""
app/models/bom_item.py
----------------------
ORM model for individual line items extracted from a BOM document.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Float, Integer, Boolean, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum

from app.db.database import Base


class ExtractionSource(str, enum.Enum):
    """How this BOM line was created."""
    OCR    = "ocr"     # extracted by OCR pipeline
    AI     = "ai"      # suggested by AI / Gemini
    MANUAL = "manual"  # manually added by the user


class BOMItem(Base):
    """
    A single line item inside a Bill of Materials for an RFQ.
    May have optional transport and consumable cost child rows.
    """
    __tablename__ = "bom_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)

    # ── Foreign keys ──────────────────────────────────────────────────────────
    rfq_id = Column(
        UUID(as_uuid=True),
        ForeignKey("rfqs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sku_master_id = Column(
        UUID(as_uuid=True),
        ForeignKey("sku_master.id", ondelete="SET NULL"),
        nullable=True,
        comment="Resolved master SKU (null if unmatched)",
    )

    # ── Item details ──────────────────────────────────────────────────────────
    sku_code          = Column(String(100), nullable=False, index=True,
                               comment="Raw SKU code as extracted from the document")
    description       = Column(String(512), nullable=True)
    quantity          = Column(Float,       nullable=False, default=1)
    unit_price        = Column(Float,       nullable=True,
                               comment="Unit price in INR at time of extraction")
    total_price       = Column(Float,       nullable=True,
                               comment="quantity × unit_price, computed field")

    # ── Extraction metadata ───────────────────────────────────────────────────
    extraction_source = Column(SAEnum(ExtractionSource), nullable=False,
                               default=ExtractionSource.MANUAL)
    ai_confidence     = Column(Float,  nullable=True,
                               comment="AI confidence score 0–100 (populated for AI rows)")
    is_accepted       = Column(Boolean, nullable=False, default=True,
                               comment="False = rejected AI suggestion, excluded from totals")

    # ── Timestamps ────────────────────────────────────────────────────────────
    created_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # ── Relationships ─────────────────────────────────────────────────────────
    rfq        = relationship("RFQ",        back_populates="bom_items")
    sku_master = relationship("SKUMaster",  back_populates="bom_items")
    transportation_costs = relationship("TransportationCost",
                                        back_populates="bom_item",
                                        cascade="all, delete-orphan")
    consumable_costs     = relationship("ConsumableCost",
                                        back_populates="bom_item",
                                        cascade="all, delete-orphan")
    ai_suggestions       = relationship("AISuggestion",
                                        back_populates="bom_item",
                                        cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return (
            f"<BOMItem id={self.id} sku={self.sku_code} "
            f"qty={self.quantity} source={self.extraction_source}>"
        )
