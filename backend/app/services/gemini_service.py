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


def suggest_price(sku_code: str | None, sku_name: str | None, description: str | None) -> dict[str, Any]:
    try:
        genai = _get_client()
    except GeminiUnavailable:
        return {
            "suggested_price": None,
            "currency": "INR",
            "confidence_score": 0.0,
            "reason": "Gemini not configured",
        }

    prompt = (
        "Suggest a unit price in INR for the following part. "
        "Return only valid JSON with suggested_price, currency, confidence_score, and reason. "
        "If you cannot estimate a price, return suggested_price as null.\n\n"
        f"sku_code: {sku_code or 'N/A'}\n"
        f"sku_name: {sku_name or 'N/A'}\n"
        f"description: {description or 'N/A'}\n"
    )

    try:
        response = genai.generate_content(prompt)
    except Exception as exc:
        print(f"[Gemini Error] suggest_price failed: {exc}")
        return {
            "suggested_price": None,
            "currency": "INR",
            "confidence_score": 0.0,
            "reason": f"AI price suggestion failed due to Gemini error: {exc}",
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
    }
