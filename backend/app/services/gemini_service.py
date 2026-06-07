import json
from typing import Any

from app.core.config import settings


class GeminiUnavailable(Exception):
    pass


def _get_client() -> Any:
    """Returns a configured GenerativeModel instance ready for generate_content() calls."""
    if not settings.GEMINI_API_KEY:
        raise GeminiUnavailable("GEMINI_API_KEY is not configured.")

    try:
        import google.generativeai as genai
    except ImportError as exc:
        raise GeminiUnavailable("google-generativeai package is not installed.") from exc

    genai.configure(api_key=settings.GEMINI_API_KEY)
    return genai.GenerativeModel(settings.GEMINI_MODEL)


def _extract_response_text(response: Any) -> str:
    """Extract plain text from a GenerativeModel.generate_content() response."""
    if response is None:
        return ""
    # Standard SDK: response.text is the simplest accessor
    if hasattr(response, "text"):
        return response.text or ""
    # Fallback: traverse candidates -> content -> parts
    if hasattr(response, "candidates"):
        try:
            return response.candidates[0].content.parts[0].text or ""
        except (IndexError, AttributeError):
            pass
    return str(response)


def _parse_json_response(text: str) -> dict[str, Any]:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Attempt to recover JSON-looking text
        first = text.find("{")
        last = text.rfind("}")
        if first != -1 and last != -1 and first < last:
            try:
                return json.loads(text[first : last + 1])
            except json.JSONDecodeError:
                pass
    return {}


def _normalize_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for item in items:
        normalized.append(
            {
                "sku_code": item.get("sku_code") or item.get("part_number") or item.get("sku") or None,
                "sku_name": item.get("sku_name") or item.get("part_name") or None,
                "description": item.get("description") or item.get("details") or None,
                "quantity": float(item.get("quantity")) if item.get("quantity") is not None else None,
                "revision": item.get("revision") or None,
            }
        )
    return normalized


def clean_text(raw_text: str) -> str:
    return "\n".join(line.strip() for line in raw_text.splitlines() if line.strip())


def structure_bom_text(raw_text: str) -> dict[str, Any]:
    try:
        genai = _get_client()
    except GeminiUnavailable:
        return {"items": []}

    prompt = (
        "Extract BOM items from the following text into JSON. "
        "Return only valid JSON with an 'items' array. "
        "Each item should contain sku_code, sku_name, description, quantity, and revision if available.\n\n"
        f"Text:\n{clean_text(raw_text)}\n"
    )

    try:
        response = genai.generate_content(prompt)
    except Exception as exc:
        print(f"[Gemini Error] structure_bom_text failed: {exc}")
        return {"items": []}
    raw = _extract_response_text(response)
    payload = _parse_json_response(raw)
    items = payload.get("items")
    if isinstance(items, list):
        return {"items": _normalize_items(items)}
    return {"items": []}


def structure_cad_text(raw_text: str) -> dict[str, Any]:
    try:
        genai = _get_client()
    except GeminiUnavailable:
        return {"items": []}

    prompt = (
        "Extract CAD component details from the following text into JSON. "
        "Return only valid JSON with an 'items' array. "
        "Each item should contain part_number, part_name, description, and quantity if available.\n\n"
        f"Text:\n{clean_text(raw_text)}\n"
    )

    try:
        response = genai.generate_content(prompt)
    except Exception as exc:
        print(f"[Gemini Error] structure_cad_text failed: {exc}")
        return {"items": []}
    raw = _extract_response_text(response)
    payload = _parse_json_response(raw)
    items = payload.get("items")
    if isinstance(items, list):
        normalized = []
        for item in items:
            normalized.append(
                {
                    "part_number": item.get("part_number") or item.get("sku_code") or None,
                    "part_name": item.get("part_name") or item.get("sku_name") or None,
                    "description": item.get("description") or None,
                    "quantity": float(item.get("quantity")) if item.get("quantity") is not None else None,
                }
            )
        return {"items": normalized}
    return {"items": []}


def analyze_search_results_for_price(
    sku_code: str | None,
    sku_name: str | None,
    description: str | None,
    supplier: str | None,
    search_results: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Ask Gemini to analyze real web-search snippets and extract a price.

    The search_results list contains Serper organic result dicts with keys:
    title, snippet, link.

    Returns:
        {
            "suggested_price": float | None,
            "currency": "INR",
            "confidence_score": float,      # 0–100
            "reason": str,
            "source_url": str | None,       # the most relevant URL from search results
        }
    """
    try:
        genai = _get_client()
    except GeminiUnavailable:
        return {
            "suggested_price": None,
            "currency": "INR",
            "confidence_score": 0.0,
            "reason": "Gemini not configured.",
            "source_url": None,
        }

    # Format top search results into a concise block for the prompt
    results_block = ""
    for i, r in enumerate(search_results[:5], 1):
        results_block += (
            f"\n[Result {i}]\n"
            f"Title: {r.get('title', '')}\n"
            f"URL: {r.get('link', '')}\n"
            f"Snippet: {r.get('snippet', '')}\n"
        )

    prompt = (
        "You are a cost estimation expert for industrial components sold in India.\n"
        "Analyze the following web search results to determine a realistic unit price in INR "
        "for the part described below.\n\n"
        "PART DETAILS:\n"
        f"  SKU Code    : {sku_code or 'N/A'}\n"
        f"  Part Name   : {sku_name or 'N/A'}\n"
        f"  Description : {description or 'N/A'}\n"
        f"  Supplier    : {supplier or 'N/A'}\n\n"
        "SEARCH RESULTS:\n"
        f"{results_block}\n\n"
        "INSTRUCTIONS:\n"
        "- Extract a specific unit price in INR from the search results if visible.\n"
        "- If prices are in USD/EUR, convert using approximate rates (1 USD ≈ 84 INR).\n"
        "- If no price is explicitly stated, estimate a realistic range and pick the midpoint.\n"
        "- Set confidence_score (0–100) based on how directly the search results mention pricing:\n"
        "  90–100 = exact price found, 60–89 = indirect price signal, below 60 = rough estimate.\n"
        "- Pick the single most relevant source_url from the results above.\n"
        "- Return ONLY valid JSON with keys: suggested_price, currency, confidence_score, reason, source_url\n"
        "- Do NOT invent source_url — only use URLs from the search results provided above.\n"
        "- If you cannot determine any price at all, return suggested_price as null.\n"
    )

    try:
        response = genai.generate_content(prompt)
    except Exception as exc:
        print(f"[Gemini Error] analyze_search_results_for_price failed: {exc}")
        return {
            "suggested_price": None,
            "currency": "INR",
            "confidence_score": 0.0,
            "reason": f"Gemini analysis failed: {exc}",
            "source_url": None,
        }

    raw = _extract_response_text(response)
    payload = _parse_json_response(raw)

    suggested_price = payload.get("suggested_price")
    if suggested_price is not None:
        try:
            suggested_price = float(suggested_price)
        except (TypeError, ValueError):
            suggested_price = None

    confidence = payload.get("confidence_score")
    try:
        confidence = float(confidence) if confidence is not None else 0.0
    except (TypeError, ValueError):
        confidence = 0.0

    # Validate source_url — only keep if it appears in the provided results
    raw_url = payload.get("source_url") or ""
    valid_urls = [r.get("link", "") for r in search_results[:5]]
    source_url = raw_url if raw_url in valid_urls else (valid_urls[0] if valid_urls else None)

    return {
        "suggested_price": suggested_price,
        "currency": payload.get("currency") or "INR",
        "confidence_score": min(max(confidence, 0.0), 100.0),
        "reason": payload.get("reason") or "Estimated from web search results.",
        "source_url": source_url,
    }


def suggest_price_gemini_only(
    sku_code: str | None,
    sku_name: str | None,
    description: str | None,
    supplier: str | None = None,
) -> dict[str, Any]:
    """
    Fallback: Ask Gemini to estimate a price without web-search results.
    Used when SERPER_API_KEY is not configured.
    source_url is always None — Gemini cannot browse the web.

    Returns:
        {
            "suggested_price": float | None,
            "currency": "INR",
            "confidence_score": float,
            "reason": str,
            "source_url": None,
        }
    """
    try:
        genai = _get_client()
    except GeminiUnavailable:
        return {
            "suggested_price": None,
            "currency": "INR",
            "confidence_score": 0.0,
            "reason": "Gemini not configured.",
            "source_url": None,
        }

    prompt = (
        "You are a cost estimation expert for industrial components sold in India.\n"
        "Estimate a realistic unit price in INR for the following part.\n\n"
        f"SKU Code    : {sku_code or 'N/A'}\n"
        f"Part Name   : {sku_name or 'N/A'}\n"
        f"Description : {description or 'N/A'}\n"
        f"Supplier    : {supplier or 'N/A'}\n\n"
        "Return ONLY valid JSON with keys: suggested_price, currency, confidence_score, reason.\n"
        "Set confidence_score between 0–100 reflecting your certainty.\n"
        "If you cannot estimate at all, set suggested_price to null.\n"
        "Do NOT include source_url — you are not browsing the web.\n"
    )

    try:
        response = genai.generate_content(prompt)
    except Exception as exc:
        print(f"[Gemini Error] suggest_price_gemini_only failed: {exc}")
        return {
            "suggested_price": None,
            "currency": "INR",
            "confidence_score": 0.0,
            "reason": f"AI price suggestion failed: {exc}",
            "source_url": None,
        }

    raw = _extract_response_text(response)
    payload = _parse_json_response(raw)

    suggested_price = payload.get("suggested_price")
    if suggested_price is not None:
        try:
            suggested_price = float(suggested_price)
        except (TypeError, ValueError):
            suggested_price = None

    confidence = payload.get("confidence_score")
    try:
        confidence = float(confidence) if confidence is not None else 0.0
    except (TypeError, ValueError):
        confidence = 0.0

    return {
        "suggested_price": suggested_price,
        "currency": payload.get("currency") or "INR",
        "confidence_score": min(max(confidence, 0.0), 100.0),
        "reason": payload.get("reason") or "Estimated based on component description.",
        "source_url": None,
    }


# Keep backward-compatible alias
def suggest_price(
    sku_code: str | None,
    sku_name: str | None,
    description: str | None,
    supplier: str | None = None,
) -> dict[str, Any]:
    """Backward-compatible wrapper — delegates to the Gemini-only path."""
    return suggest_price_gemini_only(sku_code, sku_name, description, supplier)
