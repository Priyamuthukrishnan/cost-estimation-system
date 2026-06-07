"""
app/services/price_intelligence.py
------------------------------------
Orchestrates the 3-priority price resolution waterfall for BOM items:

  Priority 1 — SKU Master DB  (sku_master.standard_price)
  Priority 2a — Serper web search + Gemini analysis
  Priority 2b — Gemini-only fallback  (if SERPER_API_KEY is not set)
  Priority 3  — PRICE_MISSING  (nothing found; user must enter manually)

Usage (from upload.py)::

    from app.services.price_intelligence import resolve_price, PriceResult

    result: PriceResult = resolve_price(
        sku_code=row["sku_code"],
        sku_name=row.get("sku_name"),
        description=row.get("description"),
        supplier=row.get("supplier"),
        db=db,
    )
    item.unit_price   = result.unit_price
    item.price_source = result.price_source
    item.price_status = result.price_status
    item.ai_confidence = result.confidence_score
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import requests

from app.core.config import settings
from app.models.bom_item import PriceSource, PriceStatus
from app.models.sku_master import SKUMaster
from app.services import gemini_service

log = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────

SERPER_ENDPOINT = "https://google.serper.dev/search"
SERPER_TIMEOUT  = 10   # seconds
MAX_SEARCH_RESULTS = 5


# ── Result dataclass ─────────────────────────────────────────────────────────


@dataclass
class PriceResult:
    """Fully resolved price information for a single BOM item."""

    # Core pricing
    unit_price:      float | None = None
    currency:        str          = "INR"
    price_source:    PriceSource | None = None
    price_status:    PriceStatus        = PriceStatus.NOT_FOUND
    sku_master_id:   Any                = None
    sku_master_description: str | None  = None

    # AI / search metadata (for AISuggestion audit record)
    confidence_score: float       = 0.0
    reasoning:        str         = ""
    source_url:       str | None  = None
    searched_at:      datetime | None = None
    original_ai_price: float | None = None   # same as unit_price when AI path taken

    @property
    def has_price(self) -> bool:
        return self.unit_price is not None

    @property
    def needs_ai_suggestion_record(self) -> bool:
        """True when an AISuggestion audit row should be created."""
        return self.price_source in (
            PriceSource.AI_WEB_SEARCH,
            PriceSource.GEMINI_FALLBACK,
        )


# ── Serper web search ─────────────────────────────────────────────────────────


def _build_search_query(
    sku_code: str | None,
    sku_name: str | None,
    description: str | None,
    supplier: str | None,
) -> str:
    """Build a concise, targeted search query for price discovery."""
    parts: list[str] = []
    if sku_name:
        parts.append(sku_name)
    elif description:
        parts.append(description[:80])
    if sku_code and sku_code != sku_name:
        parts.append(sku_code)
    if supplier:
        parts.append(supplier)
    parts.append("price INR India")
    return " ".join(parts)


def _serper_search(query: str) -> list[dict[str, Any]]:
    """
    Call the Serper Google Search API and return organic results.

    Returns an empty list on any failure — callers degrade gracefully.
    """
    api_key = settings.SERPER_API_KEY
    if not api_key:
        log.debug("[PriceIntelligence] SERPER_API_KEY not configured — skipping web search.")
        return []

    try:
        resp = requests.post(
            SERPER_ENDPOINT,
            headers={
                "X-API-KEY": api_key,
                "Content-Type": "application/json",
            },
            json={"q": query, "num": MAX_SEARCH_RESULTS, "gl": "in", "hl": "en"},
            timeout=SERPER_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        organic = data.get("organic", [])
        log.info(
            "[PriceIntelligence] Serper returned %d organic results for query: %r",
            len(organic), query,
        )
        return organic
    except requests.exceptions.Timeout:
        log.warning("[PriceIntelligence] Serper search timed out for query: %r", query)
    except requests.exceptions.RequestException as exc:
        log.warning("[PriceIntelligence] Serper request failed: %s", exc)
    except Exception as exc:
        log.error("[PriceIntelligence] Unexpected Serper error: %s", exc)
    return []


# ── Priority 1 — SKU Master lookup ───────────────────────────────────────────


def _check_sku_master(
    sku_code: str | None,
    sku_name: str | None,
    description: str | None,
    db: Any
) -> PriceResult | None:
    """Return a PriceResult if matched against sku_master by sku_code, sku_name, or description."""
    from sqlalchemy import func

    allow_zero = getattr(settings, "ALLOW_ZERO_PRICES", False)

    # 1. Exact match on sku_code / part number
    if sku_code:
        master = db.query(SKUMaster).filter(SKUMaster.sku_code == sku_code).first()
        if master and master.standard_price is not None:
            price_valid = (master.standard_price >= 0) if allow_zero else (master.standard_price > 0)
            if price_valid:
                log.info(
                    "[PriceIntelligence] SKU %r matched exact sku_code in master — price=%.2f",
                    sku_code, master.standard_price,
                )
                return PriceResult(
                    unit_price=master.standard_price,
                    currency=master.currency or "INR",
                    price_source=PriceSource.MASTER_DB,
                    price_status=PriceStatus.FOUND,
                    confidence_score=100.0,
                    reasoning="Price sourced from SKU master catalogue (exact SKU code match).",
                    sku_master_id=master.id,
                    sku_master_description=master.description or master.sku_name,
                )

    # 2. Normalized match on sku_name / part name
    if sku_name:
        norm_name = sku_name.strip().lower()
        master = db.query(SKUMaster).filter(func.lower(SKUMaster.sku_name) == norm_name).first()
        if master and master.standard_price is not None:
            price_valid = (master.standard_price >= 0) if allow_zero else (master.standard_price > 0)
            if price_valid:
                log.info(
                    "[PriceIntelligence] SKU name %r matched normalized sku_name in master — price=%.2f",
                    sku_name, master.standard_price,
                )
                return PriceResult(
                    unit_price=master.standard_price,
                    currency=master.currency or "INR",
                    price_source=PriceSource.MASTER_DB,
                    price_status=PriceStatus.FOUND,
                    confidence_score=100.0,
                    reasoning="Price sourced from SKU master catalogue (normalized SKU name match).",
                    sku_master_id=master.id,
                    sku_master_description=master.description or master.sku_name,
                )

    # 3. Normalized match on description
    if description:
        norm_desc = description.strip().lower()
        master = db.query(SKUMaster).filter(func.lower(SKUMaster.description) == norm_desc).first()
        if master and master.standard_price is not None:
            price_valid = (master.standard_price >= 0) if allow_zero else (master.standard_price > 0)
            if price_valid:
                log.info(
                    "[PriceIntelligence] Description %r matched normalized description in master — price=%.2f",
                    description, master.standard_price,
                )
                return PriceResult(
                    unit_price=master.standard_price,
                    currency=master.currency or "INR",
                    price_source=PriceSource.MASTER_DB,
                    price_status=PriceStatus.FOUND,
                    confidence_score=100.0,
                    reasoning="Price sourced from SKU master catalogue (normalized description match).",
                    sku_master_id=master.id,
                    sku_master_description=master.description or master.sku_name,
                )

    return None


# ── Priority 2a — Serper + Gemini ────────────────────────────────────────────


def _ai_web_search(
    sku_code: str | None,
    sku_name: str | None,
    description: str | None,
    supplier: str | None,
) -> PriceResult | None:
    """
    Run a real web search via Serper, then send results to Gemini for analysis.
    Returns None when no price can be extracted.
    """
    query = _build_search_query(sku_code, sku_name, description, supplier)
    search_results = _serper_search(query)

    if not search_results:
        return None  # Caller will try Gemini-only fallback

    searched_at = datetime.now(timezone.utc)
    analysis = gemini_service.analyze_search_results_for_price(
        sku_code=sku_code,
        sku_name=sku_name,
        description=description,
        supplier=supplier,
        search_results=search_results,
    )

    price = analysis.get("suggested_price")
    if price is None:
        log.info("[PriceIntelligence] Gemini found no price in search results for %r.", sku_code)
        return None

    log.info(
        "[PriceIntelligence] AI_WEB_SEARCH price=%.2f confidence=%.1f for %r",
        price, analysis.get("confidence_score", 0), sku_code,
    )
    return PriceResult(
        unit_price=price,
        currency=analysis.get("currency", "INR"),
        price_source=PriceSource.AI_WEB_SEARCH,
        price_status=PriceStatus.AI_SUGGESTED,
        confidence_score=analysis.get("confidence_score", 0.0),
        reasoning=analysis.get("reason", ""),
        source_url=analysis.get("source_url"),
        searched_at=searched_at,
        original_ai_price=price,
    )


# ── Priority 2b — Gemini-only fallback ───────────────────────────────────────


def _gemini_fallback(
    sku_code: str | None,
    sku_name: str | None,
    description: str | None,
    supplier: str | None,
) -> PriceResult | None:
    """Pure Gemini estimation without web search. source_url is always None."""
    searched_at = datetime.now(timezone.utc)
    result = gemini_service.suggest_price_gemini_only(
        sku_code=sku_code,
        sku_name=sku_name,
        description=description,
        supplier=supplier,
    )
    price = result.get("suggested_price")
    if price is None:
        log.info("[PriceIntelligence] Gemini fallback returned no price for %r.", sku_code)
        return None

    log.info(
        "[PriceIntelligence] GEMINI_FALLBACK price=%.2f confidence=%.1f for %r",
        price, result.get("confidence_score", 0), sku_code,
    )
    return PriceResult(
        unit_price=price,
        currency=result.get("currency", "INR"),
        price_source=PriceSource.GEMINI_FALLBACK,
        price_status=PriceStatus.AI_SUGGESTED,
        confidence_score=result.get("confidence_score", 0.0),
        reasoning=result.get("reason", ""),
        source_url=None,   # Gemini cannot browse the web
        searched_at=searched_at,
        original_ai_price=price,
    )


# ── Public API ────────────────────────────────────────────────────────────────


def resolve_price(
    sku_code: str | None,
    sku_name: str | None = None,
    description: str | None = None,
    supplier: str | None = None,
    extracted_price: float | None = None,
    db: Any = None,
) -> PriceResult:
    """
    Full 3-priority price waterfall for a BOM item.

    Args:
        sku_code:        Part number / SKU code.
        sku_name:        Short part name.
        description:     Full description.
        supplier:        Supplier / manufacturer hint.
        extracted_price: Price already present in the uploaded BOM document.
        db:              SQLAlchemy Session for SKU Master lookup.

    Returns:
        PriceResult with unit_price, price_source, price_status, and audit fields.
    """
    # ── Priority 1: SKU Master ────────────────────────────────────────────────
    if db:
        master_result = _check_sku_master(sku_code, sku_name, description, db)
        if master_result:
            return master_result

    # ── BOM Document price (use it like MASTER_DB when present) ───────────────
    if extracted_price is not None:
        log.info("[PriceIntelligence] Using price from BOM document for %r.", sku_code)
        return PriceResult(
            unit_price=extracted_price,
            currency="INR",
            price_source=PriceSource.BOM_DOC,
            price_status=PriceStatus.FOUND,
            confidence_score=95.0,
            reasoning="Price extracted directly from the uploaded BOM document.",
        )

    # ── Priority 2a: Serper + Gemini ─────────────────────────────────────────
    if settings.SERPER_API_KEY:
        web_result = _ai_web_search(sku_code, sku_name, description, supplier)
        if web_result:
            return web_result
    else:
        log.debug(
            "[PriceIntelligence] No SERPER_API_KEY — skipping web search for %r, "
            "trying Gemini fallback.", sku_code,
        )

    # ── Priority 2b: Gemini-only fallback ─────────────────────────────────────
    gemini_result = _gemini_fallback(sku_code, sku_name, description, supplier)
    if gemini_result:
        return gemini_result

    # ── Priority 3: Not found ─────────────────────────────────────────────────
    log.info("[PriceIntelligence] No price found for SKU %r.", sku_code)
    return PriceResult(
        unit_price=None,
        price_source=None,
        price_status=PriceStatus.NOT_FOUND,
        reasoning="No price could be determined from any source.",
    )
