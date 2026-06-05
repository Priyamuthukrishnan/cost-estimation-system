"""
app/api/__init__.py
-------------------
API package — aggregates all feature routers into a single APIRouter
so main.py has a single clean include_router() call.

Registered routers
------------------
  health      → GET /          (liveness)
              → GET /health    (readiness / DB check)
  rfqs        → GET  /api/rfqs
              → GET  /api/rfqs/{id}
              → POST /api/rfqs
  bom_items   → POST /api/bom-items
              → GET  /api/rfqs/{rfq_id}/bom-items
  sku_prices  → GET  /api/sku-prices
  quotations  → GET  /api/rfqs/{rfq_id}/quotation
              → POST /api/rfqs/{rfq_id}/quotation
"""

from fastapi import APIRouter
from app.api.health import router as health_router
from app.api.rfqs import router as rfqs_router
from app.api.bom_items import router as bom_items_router
from app.api.sku_prices import router as sku_prices_router
from app.api.quotations import router as quotations_router
from app.api.upload import router as upload_router
from app.api.ai_suggestions import router as ai_suggestions_router

# Top-level router — all feature routers mount here
api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(rfqs_router)
api_router.include_router(bom_items_router)
api_router.include_router(sku_prices_router)
api_router.include_router(quotations_router)
api_router.include_router(upload_router)
api_router.include_router(ai_suggestions_router)

__all__ = ["api_router"]
