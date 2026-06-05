"""
app/models/sku_master.py
------------------------
Master catalogue of SKUs / price list.
BOM items reference this table for pricing.

Columns added for BoM.xlsx import:
  sku_name         — PART NAME from Excel
  revision         — REV from Excel
  default_quantity — QTY from Excel (reference qty, not a stock level)
  price_source     — Where the price came from: BOM_UPLOAD | GEMINI_AI | MANUAL
  price_status     — PRICE_MISSING | GEMINI_SUGGESTED | CONFIRMED
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Float, Text, Boolean, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.database import Base


class SKUMaster(Base):
    """
    Master catalogue entry for a stockable part / component.
    Acts as the canonical price reference used during cost estimation.
    """
    __tablename__ = "sku_master"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)

    # ── Identification ────────────────────────────────────────────────────────
    sku_code     = Column(String(100), unique=True, nullable=False, index=True,
                          comment="Unique part number / SKU code (PART NUMBER in BOM Excel)")
    sku_name     = Column(String(512), nullable=True,
                          comment="Part name / short label (PART NAME in BOM Excel)")
    description  = Column(String(512), nullable=True,
                          comment="Full description (DESCRIPTION in BOM Excel)")
    category     = Column(String(128), nullable=True,
                          comment="Product category, e.g. Fasteners, Bearings")
    revision     = Column(String(50),  nullable=True,
                          comment="Part revision identifier (REV in BOM Excel)")
    unit_of_measure = Column(String(20), nullable=False, default="EA",
                             comment="EA=each, KG=kilogram, MT=meter …")

    # ── BOM reference quantity ────────────────────────────────────────────────
    default_quantity = Column(Float, nullable=True,
                              comment="Default / reference quantity from BOM Excel (QTY)")

    # ── Pricing ───────────────────────────────────────────────────────────────
    standard_price = Column(Float, nullable=True,
                            comment="Standard catalogue unit price in INR")
    currency       = Column(String(10), nullable=False, default="INR")

    # ── Price provenance ──────────────────────────────────────────────────────
    price_source = Column(String(50), nullable=True, default="BOM_UPLOAD",
                          comment="BOM_UPLOAD | GEMINI_AI | MANUAL | DB")
    price_status = Column(String(50), nullable=True, default="PRICE_MISSING",
                          comment="PRICE_MISSING | GEMINI_SUGGESTED | CONFIRMED")

    # ── Meta ──────────────────────────────────────────────────────────────────
    is_active   = Column(Boolean, nullable=False, default=True)
    notes       = Column(Text, nullable=True)
    created_at  = Column(DateTime(timezone=True),
                         default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at  = Column(DateTime(timezone=True),
                         default=lambda: datetime.now(timezone.utc),
                         onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # ── Relationships ─────────────────────────────────────────────────────────
    bom_items = relationship("BOMItem", back_populates="sku_master")

    def __repr__(self) -> str:
        return (
            f"<SKUMaster sku_code={self.sku_code} "
            f"sku_name={self.sku_name} price={self.standard_price} "
            f"status={self.price_status}>"
        )
