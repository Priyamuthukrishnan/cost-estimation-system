"""
app/models/rfq.py
-----------------
ORM model for the core RFQ (Request for Quotation) entity.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Float, DateTime, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum

from app.db.database import Base


class RFQStatus(str, enum.Enum):
    """Lifecycle states for an RFQ record."""
    PENDING   = "pending"
    REVIEWING = "reviewing"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    APPROVED  = "approved"


class RFQ(Base):
    """
    Central RFQ record.
    Every other entity (documents, BOM items, quotations …) links back to this.
    """
    __tablename__ = "rfqs"

    # ── Primary key ───────────────────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
        comment="Surrogate UUID primary key",
    )

    # ── Business fields ───────────────────────────────────────────────────────
    rfq_number  = Column(String(50),  unique=True, nullable=False, index=True,
                         comment="Human-readable RFQ identifier, e.g. RFQ-2026-001")
    customer    = Column(String(255), nullable=False,
                         comment="Customer / company name")
    status      = Column(SAEnum(RFQStatus), nullable=False,
                         default=RFQStatus.PENDING,
                         comment="Current lifecycle status")
    total_value = Column(Float, nullable=True,
                         comment="Final quoted value in INR")

    # ── Timestamps ────────────────────────────────────────────────────────────
    created_at  = Column(DateTime(timezone=True),
                         default=lambda: datetime.now(timezone.utc),
                         nullable=False)
    updated_at  = Column(DateTime(timezone=True),
                         default=lambda: datetime.now(timezone.utc),
                         onupdate=lambda: datetime.now(timezone.utc),
                         nullable=False)

    # ── Relationships ─────────────────────────────────────────────────────────
    documents          = relationship("UploadedDocument",   back_populates="rfq",
                                      cascade="all, delete-orphan")
    bom_items          = relationship("BOMItem",            back_populates="rfq",
                                      cascade="all, delete-orphan")
    cad_items          = relationship("CADItem",            back_populates="rfq",
                                      cascade="all, delete-orphan")
    ai_suggestions     = relationship("AISuggestion",       back_populates="rfq",
                                      cascade="all, delete-orphan")
    transportation_costs = relationship("TransportationCost", back_populates="rfq",
                                        cascade="all, delete-orphan")
    consumable_costs   = relationship("ConsumableCost",     back_populates="rfq",
                                      cascade="all, delete-orphan")
    quotation_summary  = relationship("QuotationSummary",   back_populates="rfq",
                                      uselist=False,
                                      cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<RFQ id={self.id} rfq_number={self.rfq_number} status={self.status}>"
