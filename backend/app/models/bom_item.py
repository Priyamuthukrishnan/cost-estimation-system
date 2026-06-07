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


class PriceSource(str, enum.Enum):
    """Where the final unit_price value came from."""
    MASTER_DB       = "MASTER_DB"        # Priority 1 — found in sku_master.standard_price
    AI_WEB_SEARCH   = "AI_WEB_SEARCH"    # Priority 2a — Serper web search + Gemini analysis
    GEMINI_FALLBACK = "GEMINI_FALLBACK"  # Priority 2b — Gemini estimation only (no Serper key)
    BOM_DOC         = "BOM_DOC"          # Price present in the uploaded BOM document
    MANUAL          = "MANUAL"           # Priority 3 — user-entered override


class PriceStatus(str, enum.Enum):
    """Lifecycle state of the price for this item."""
    FOUND          = "FOUND"           # Confirmed price from sku_master or BOM doc
    AI_SUGGESTED   = "AI_SUGGESTED"    # AI proposed a price — awaiting user review
    MANUAL_ENTERED = "MANUAL_ENTERED"  # User entered or overrode a price
    NOT_FOUND      = "NOT_FOUND"       # No price could be determined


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

    # ── Price provenance (AI Price Intelligence) ──────────────────────────────
    price_source = Column(
        SAEnum(PriceSource),
        nullable=True,
        comment="Where the unit_price came from: MASTER_DB | AI_WEB_SEARCH | GEMINI_FALLBACK | BOM_DOC | MANUAL",
    )
    price_status = Column(
        SAEnum(PriceStatus),
        nullable=True,
        default=PriceStatus.NOT_FOUND,
        comment="Lifecycle state: FOUND | AI_SUGGESTED | MANUAL_ENTERED | NOT_FOUND",
    )
    source_type = Column(
        String(50),
        nullable=True,
        comment="Origin / reason of this BOM item (AI_CAD_SUGGESTED, AI_ADDED, RECONCILED, MERGED)",
    )
    original_bom_qty = Column(
        Float,
        nullable=True,
        comment="Original quantity from uploaded BOM before reconciliation",
    )
    original_cad_qty = Column(
        Float,
        nullable=True,
        comment="Original quantity from uploaded CAD before reconciliation",
    )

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

    @property
    def confidence_score(self) -> float | None:
        return self.ai_confidence

    @property
    def source_url(self) -> str | None:
        for sug in self.ai_suggestions:
            if sug.source_url:
                return sug.source_url
        return None

    def __repr__(self) -> str:
        return (
            f"<BOMItem id={self.id} sku={self.sku_code} "
            f"qty={self.quantity} source={self.extraction_source} "
            f"price_status={self.price_status}>"
        )
