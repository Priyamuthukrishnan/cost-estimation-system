import re
from pathlib import Path
from typing import Any

CAD_FIELD_ALIASES = {
    "part_number": ["part number", "part_number", "sku", "pn", "part_no", "partno"],
    "part_name": ["part name", "part_name", "component", "item", "name", "description"],
    "quantity": ["qty", "quantity", "count"],
}


def _normalize_column(name: str) -> str:
    return str(name or "").strip().lower()


def _parse_quantity(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        cleaned = str(value).strip()
        match = re.search(r"\d+(?:\.\d+)?", cleaned)
        if match:
            return float(match.group(0))
    return None


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text and text.lower() not in {"", "na", "n/a", "none", "nan", "-"} else None


def parse_text(raw_text: str, lines: list[str] | None = None) -> list[dict[str, Any]]:
    content = raw_text or ""
    parsed: list[dict[str, Any]] = []
    source_lines = lines if lines is not None else content.splitlines()

    for line in source_lines:
        text = str(line).strip()
        if not text:
            continue

        if ":" in text:
            parts = {k.strip().lower(): v.strip() for k, v in (segment.split(":", 1) for segment in text.split(";") if ":" in segment)}
            part_number = None
            part_name = None
            quantity = None
            for key, value in parts.items():
                if any(alias in key for alias in CAD_FIELD_ALIASES["part_number"]):
                    part_number = _clean_text(value)
                elif any(alias in key for alias in CAD_FIELD_ALIASES["part_name"]):
                    part_name = _clean_text(value)
                elif any(alias in key for alias in CAD_FIELD_ALIASES["quantity"]):
                    quantity = _parse_quantity(value)
            if part_number:
                parsed.append(
                    {
                        "part_number": part_number,
                        "part_name": part_name,
                        "description": part_name,
                        "quantity": quantity or 1.0,
                    }
                )
                continue

        match = re.match(r"^(?P<part>[A-Za-z0-9\-_/]+)\s+(.+?)\s+(?P<qty>\d+(?:\.\d+)?)$", text)
        if match:
            parsed.append(
                {
                    "part_number": match.group("part").strip(),
                    "part_name": match.group(2).strip(),
                    "description": match.group(2).strip(),
                    "quantity": float(match.group("qty")),
                }
            )
            continue

        tokens = re.split(r"\s{2,}|\t", text)
        if len(tokens) >= 2:
            part_number = _clean_text(tokens[0])
            if part_number:
                quantity = _parse_quantity(tokens[-1])
                parsed.append(
                    {
                        "part_number": part_number,
                        "part_name": _clean_text(" ".join(tokens[1:-1])) or _clean_text(tokens[1]),
                        "description": _clean_text(" ".join(tokens[1:-1])) or _clean_text(tokens[1]),
                        "quantity": quantity or 1.0,
                    }
                )

    return parsed
