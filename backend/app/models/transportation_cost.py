"""
app/models/transportation_cost.py
----------------------------------
ORM model for transportation / logistics cost attached to a BOM item.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Float, Text, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum

from app.db.database import Base


class TransportMode(str, enum.Enum):
    ROAD    = "road"
    RAIL    = "rail"
    AIR     = "air"
    SEA     = "sea"
    COURIER = "courier"
    OTHER   = "other"


class TransportationCost(Base):
    """
    Logistics cost record for a specific BOM item within an RFQ.
    One BOM item can have at most one transportation cost row.
    """
    __tablename__ = "transportation_costs"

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
        unique=True,          # one transport row per BOM item
    )

    # ── Logistics details ─────────────────────────────────────────────────────
    transport_mode    = Column(SAEnum(TransportMode), nullable=False,
                               default=TransportMode.ROAD)
    supplier_location = Column(String(512), nullable=True,
                               comment="Origin city / address of the supplier")
    destination       = Column(String(512), nullable=True,
                               comment="Delivery destination (defaults to plant)")
    distance_km       = Column(Float, nullable=True)
    cost_inr          = Column(Float, nullable=False, default=0.0,
                               comment="Transportation cost in INR")
    remarks           = Column(Text, nullable=True)

    # ── Timestamps ────────────────────────────────────────────────────────────
    created_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # ── Relationships ─────────────────────────────────────────────────────────
    rfq      = relationship("RFQ",     back_populates="transportation_costs")
    bom_item = relationship("BOMItem", back_populates="transportation_costs")

    def __repr__(self) -> str:
        return (
            f"<TransportationCost id={self.id} mode={self.transport_mode} "
            f"cost={self.cost_inr}>"
        )
