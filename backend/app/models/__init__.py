"""
app/models/__init__.py
-----------------------
Central import registry for all ORM models.

Importing this module guarantees that every model class is registered
with SQLAlchemy's metadata BEFORE create_all() or Alembic migrations run.
"""

from app.models.rfq import RFQ, RFQStatus                                  # noqa: F401
from app.models.uploaded_document import UploadedDocument, DocumentType    # noqa: F401
from app.models.sku_master import SKUMaster                                 # noqa: F401
from app.models.bom_item import BOMItem, ExtractionSource, PriceSource, PriceStatus  # noqa: F401
from app.models.cad_item import CADItem                                     # noqa: F401
from app.models.ai_suggestion import AISuggestion, SuggestionStatus         # noqa: F401
from app.models.transportation_cost import TransportationCost, TransportMode # noqa: F401
from app.models.consumable_cost import ConsumableCost                       # noqa: F401
from app.models.quotation_summary import QuotationSummary                   # noqa: F401

__all__ = [
    # Core entity
    "RFQ",
    "RFQStatus",
    # Documents
    "UploadedDocument",
    "DocumentType",
    # SKU catalogue
    "SKUMaster",
    # BOM
    "BOMItem",
    "ExtractionSource",
    "PriceSource",
    "PriceStatus",
    # CAD
    "CADItem",
    # AI
    "AISuggestion",
    "SuggestionStatus",
    # Costs
    "TransportationCost",
    "TransportMode",
    "ConsumableCost",
    # Output
    "QuotationSummary",
]
