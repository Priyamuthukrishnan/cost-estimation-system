"""
app/models/quotation_summary.py
--------------------------------
ORM model for the final computed cost breakdown of a completed RFQ.
One-to-one with RFQ.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, Float, Text, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.database import Base


class QuotationSummary(Base):
    """
    Aggregated cost summary generated after all BOM items, transport costs,
    consumable costs, and operating expenses have been entered.

    Stored as a denormalised snapshot so historical quotes are immutable
    even if master data changes.
    """
    __tablename__ = "quotation_summaries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)

    # ── Foreign key (1-to-1) ─────────────────────────────────────────────────
    rfq_id = Column(
        UUID(as_uuid=True),
        ForeignKey("rfqs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,          # enforces one summary per RFQ
        index=True,
    )

    # ── Material costs ────────────────────────────────────────────────────────
    material_cost       = Column(Float, nullable=False, default=0.0,
                                 comment="Sum of BOM item line totals (INR)")
    ai_suggested_cost   = Column(Float, nullable=False, default=0.0,
                                 comment="Subset of material_cost from AI-sourced items")
    transportation_cost = Column(Float, nullable=False, default=0.0,
                                 comment="Sum of all transportation cost rows (INR)")
    consumable_cost     = Column(Float, nullable=False, default=0.0,
                                 comment="Sum of all consumable cost rows (INR)")

    # ── Purchase component costs ──────────────────────────────────────────────
    on_demand_cost  = Column(Float, nullable=False, default=0.0)
    long_term_cost  = Column(Float, nullable=False, default=0.0)
    facility_cost   = Column(Float, nullable=False, default=0.0)

    # ── Operating expenses ────────────────────────────────────────────────────
    opex_cost    = Column(Float, nullable=False, default=0.0)
    compute_cost = Column(Float, nullable=False, default=0.0)
    labour_cost  = Column(Float, nullable=False, default=0.0)
    process_cost = Column(Float, nullable=False, default=0.0)

    # ── Grand total ───────────────────────────────────────────────────────────
    total_cost = Column(Float, nullable=False, default=0.0,
                        comment="Sum of all cost components (INR)")

    # ── Currency & version ────────────────────────────────────────────────────
    currency        = Column(String(10), nullable=False, default="INR")
    version         = Column(String(20), nullable=False, default="1.0",
                             comment="Quote version for revision tracking")
    notes           = Column(Text, nullable=True)

    # ── Timestamps ────────────────────────────────────────────────────────────
    generated_at = Column(DateTime(timezone=True),
                          default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at   = Column(DateTime(timezone=True),
                          default=lambda: datetime.now(timezone.utc),
                          onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # ── Relationship ──────────────────────────────────────────────────────────
    rfq = relationship("RFQ", back_populates="quotation_summary")

    def __repr__(self) -> str:
        return (
            f"<QuotationSummary rfq_id={self.rfq_id} "
            f"total={self.total_cost} version={self.version}>"
        )
