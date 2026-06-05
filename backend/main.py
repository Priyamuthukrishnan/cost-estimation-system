"""
main.py
-------
FastAPI application entry point for the RFQ Cost Estimation API.

Responsibilities
----------------
- Creates the FastAPI app instance with metadata.
- Registers CORS middleware (allows Vite dev server on port 5173).
- Mounts all API routers under /api/v1.
- Exposes OpenAPI docs at /docs (Swagger) and /redoc.

Run with:
    uvicorn main:app --reload --host 0.0.0.0 --port 8000
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api import api_router


# ── Application factory ───────────────────────────────────────────────────────

def create_application() -> FastAPI:
    """Construct and configure the FastAPI application."""

    application = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.PROJECT_VERSION,
        description=(
            "Enterprise API for RFQ document ingestion, OCR/AI-assisted "
            "cost extraction, and quotation generation."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # ── CORS ──────────────────────────────────────────────────────────────────
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routers ───────────────────────────────────────────────────────────────
    # Health endpoints live at root level (GET / and GET /health)
    # Future feature routers will be mounted under /api/v1
    application.include_router(api_router)

    return application


app = create_application()


# ── Dev entrypoint ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info",
    )
