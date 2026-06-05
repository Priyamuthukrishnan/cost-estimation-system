"""
app/models/consumable_cost.py
------------------------------
ORM model for consumable / indirect material cost attached to a BOM item.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Float, Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.database import Base


class ConsumableCost(Base):
    """
    Consumable / indirect material cost (cutting oil, abrasives, lubricants, …)
    linked to a specific BOM item in an RFQ.
    One BOM item can have at most one consumable cost row.
    """
    __tablename__ = "consumable_costs"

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
        nullable=False,
        index=True,
        unique=True,          # one consumable row per BOM item
    )

    # ── Cost details ──────────────────────────────────────────────────────────
    item_name   = Column(String(256), nullable=False,
                         comment="Name of the consumable, e.g. Cutting Oil")
    quantity    = Column(Float, nullable=False, default=1.0)
    unit_cost   = Column(Float, nullable=False, default=0.0,
                         comment="Unit cost per quantity in INR")
    total_cost  = Column(Float, nullable=False, default=0.0,
                         comment="quantity × unit_cost")
    remarks     = Column(Text, nullable=True)

    # ── Timestamps ────────────────────────────────────────────────────────────
    created_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # ── Relationships ─────────────────────────────────────────────────────────
    rfq      = relationship("RFQ",     back_populates="consumable_costs")
    bom_item = relationship("BOMItem", back_populates="consumable_costs")

    def __repr__(self) -> str:
        return (
            f"<ConsumableCost id={self.id} item={self.item_name} "
            f"total={self.total_cost}>"
        )
