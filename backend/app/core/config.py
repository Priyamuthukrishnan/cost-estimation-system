"""
app/core/config.py
------------------
Centralised application settings.
Reads values from the .env file at the project root using pydantic BaseSettings.
"""

import os
from dotenv import load_dotenv

# config.py lives at: backend/app/core/config.py
# BASE_DIR resolves to: backend/
# .env lives at:        rfq-cost-estimation-system/.env  (one level above backend/)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_env_path = os.path.join(BASE_DIR, "..", ".env")
load_dotenv(_env_path)


class Settings:
    """Application-level configuration container."""

    # ── Project metadata ─────────────────────────────────────────────────────
    PROJECT_NAME: str = "RFQ Cost Estimation API"
    PROJECT_VERSION: str = "1.0.0"
    API_PREFIX: str = "/api/v1"

    # ── Database ──────────────────────────────────────────────────────────────
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")

    # ── CORS ─────────────────────────────────────────────────────────────────
    ALLOWED_ORIGINS: list = [
        "http://localhost:5173",   # Vite dev server
        "http://localhost:3000",
        "http://127.0.0.1:5173",
    ]

    # ── Environment ───────────────────────────────────────────────────────────
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = ENVIRONMENT == "development"

    # ── Uploads ───────────────────────────────────────────────────────────
    UPLOAD_FOLDER: str = os.getenv("UPLOAD_FOLDER", os.path.join(BASE_DIR, "uploads"))

    # ── Gemini AI ──────────────────────────────────────────────────────────
    GEMINI_API_KEY: str | None = os.getenv("GEMINI_API_KEY")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

    # ── Web Search (Serper API) ────────────────────────────────────────────────
    # Sign up at https://serper.dev — free tier is 2 500 queries/month.
    # Leave blank to skip real web search and fall back to Gemini-only estimation.
    SERPER_API_KEY: str | None = os.getenv("SERPER_API_KEY")

    # ── Quantity Reconciliation ──────────────────────────────────────────────
    # Options: "ADDITIVE" (default), "BOM_ONLY", "CAD_ONLY"
    QUANTITY_RECONCILIATION_STRATEGY: str = os.getenv("QUANTITY_RECONCILIATION_STRATEGY", "ADDITIVE")

    # ── Zero Price Handling ──────────────────────────────────────────────────
    ALLOW_ZERO_PRICES: bool = os.getenv("ALLOW_ZERO_PRICES", "false").lower() == "true"



# Single shared instance used across the application
settings = Settings()
