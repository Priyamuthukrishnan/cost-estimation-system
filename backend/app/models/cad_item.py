"""
app/models/cad_item.py
----------------------
ORM model for structured data extracted from CAD / engineering drawings.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Float, Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.database import Base


class CADItem(Base):
    """
    Represents a component or annotation extracted from a CAD drawing
    that belongs to an RFQ.  Populated by the CAD extraction pipeline.
    """
    __tablename__ = "cad_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)

    # ── Foreign key ───────────────────────────────────────────────────────────
    rfq_id = Column(
        UUID(as_uuid=True),
        ForeignKey("rfqs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # ── Extracted data ────────────────────────────────────────────────────────
    part_number   = Column(String(100), nullable=True,
                           comment="Part number as labelled in the drawing")
    description   = Column(String(512), nullable=True)
    material      = Column(String(256), nullable=True,
                           comment="Material specification, e.g. SS304, EN8")
    dimensions    = Column(String(512), nullable=True,
                           comment="Free-form dimension string, e.g. 100×50×10 mm")
    weight_kg     = Column(Float, nullable=True)
    quantity      = Column(Float, nullable=True, default=1)
    drawing_ref   = Column(String(255), nullable=True,
                           comment="Source drawing file or sheet reference")
    raw_text      = Column(Text, nullable=True,
                           comment="Full raw text extracted from this drawing region")

    # ── Timestamps ────────────────────────────────────────────────────────────
    created_at = Column(DateTime(timezone=True),
                        default=lambda: datetime.now(timezone.utc), nullable=False)

    # ── Relationship ──────────────────────────────────────────────────────────
    rfq = relationship("RFQ", back_populates="cad_items")

    def __repr__(self) -> str:
        return f"<CADItem id={self.id} part={self.part_number} rfq={self.rfq_id}>"
