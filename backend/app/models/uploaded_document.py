"""
app/models/uploaded_document.py
--------------------------------
ORM model for files uploaded against an RFQ (BOM sheets, CAD drawings, etc.).
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, BigInteger, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum

from app.db.database import Base


class DocumentType(str, enum.Enum):
    BOM = "bom"
    CAD = "cad"
    OTHER = "other"


class UploadedDocument(Base):
    """Stores metadata about files uploaded for an RFQ."""
    __tablename__ = "uploaded_documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)

    # ── FK ────────────────────────────────────────────────────────────────────
    rfq_id = Column(
        UUID(as_uuid=True),
        ForeignKey("rfqs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Parent RFQ",
    )

    # ── File metadata ─────────────────────────────────────────────────────────
    document_type  = Column(SAEnum(DocumentType), nullable=False)
    original_name  = Column(String(512), nullable=False,
                            comment="Original filename as uploaded by the user")
    stored_path    = Column(String(1024), nullable=False,
                            comment="Relative path on disk or object-store key")
    mime_type      = Column(String(128),  nullable=True)
    file_size_bytes = Column(BigInteger,  nullable=True)

    # ── Timestamps ────────────────────────────────────────────────────────────
    uploaded_at = Column(DateTime(timezone=True),
                         default=lambda: datetime.now(timezone.utc),
                         nullable=False)

    # ── Relationships ─────────────────────────────────────────────────────────
    rfq = relationship("RFQ", back_populates="documents")

    def __repr__(self) -> str:
        return f"<UploadedDocument id={self.id} type={self.document_type} name={self.original_name}>"
