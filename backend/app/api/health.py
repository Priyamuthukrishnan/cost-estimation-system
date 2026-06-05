"""
app/api/health.py
-----------------
Health-check endpoints for the RFQ Cost Estimation API.

Routes
------
GET /          → lightweight liveness probe (no DB call)
GET /health    → readiness probe — verifies Neon PostgreSQL connectivity
"""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import OperationalError

from app.db.database import check_db_connection

router = APIRouter(tags=["Health"])


# ── Liveness ──────────────────────────────────────────────────────────────────

@router.get(
    "/",
    summary="API liveness check",
    response_description="Confirms the API process is running",
)
def root():
    """
    Lightweight liveness probe — no database call.
    Returns immediately to confirm the FastAPI process is alive.
    """
    return {"message": "RFQ Cost Estimation API Running"}


# ── Readiness / DB health ─────────────────────────────────────────────────────

@router.get(
    "/health",
    summary="Database connectivity check",
    response_description="Database status and API metadata",
)
def health_check():
    """
    Readiness probe that executes a `SELECT 1` against Neon PostgreSQL.

    - **200 OK**   → API + database are both healthy.
    - **503**      → Database is unreachable (connection / auth error).
    """
    try:
        check_db_connection()
        db_status = "connected"
    except OperationalError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "unhealthy",
                "database": "unreachable",
                "error": str(exc),
            },
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "unhealthy",
                "database": "error",
                "error": str(exc),
            },
        ) from exc

    return {
        "status": "healthy",
        "database": db_status,
        "api": "RFQ Cost Estimation API",
        "version": "1.0.0",
    }
