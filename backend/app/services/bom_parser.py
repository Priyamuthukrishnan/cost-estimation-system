import re
from pathlib import Path
from typing import Any

import pandas as pd

BOM_COLUMN_ALIASES = {
    "sku_code": ["part number", "sku", "pn", "part_no", "partno"],
    "sku_name": ["part name", "sku name", "item", "component", "name"],
    "description": ["description", "details", "item description"],
    "quantity": ["qty", "quantity", "count"],
}


def _normalize_column(name: str) -> str:
    return str(name or "").strip().lower()


def _find_column(columns: list[str], targets: list[str]) -> str | None:
    for target in targets:
        for column in columns:
            if _normalize_column(target) == _normalize_column(column):
                return column
    return None


def _parse_quantity(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        string = str(value).strip()
        if not string:
            return None
        match = re.search(r"\d+(?:\.\d+)?", string)
        if match:
            return float(match.group(0))
    return None


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text and text.lower() not in {"", "na", "n/a", "none", "nan", "-"} else None


def parse_spreadsheet(path: Path) -> list[dict[str, Any]]:
    ext = path.suffix.lower()
    if ext == ".csv":
        df = pd.read_csv(path)
    else:
        df = pd.read_excel(path, engine="openpyxl")

    if df.empty:
        return []

    columns = list(df.columns)
    key_columns = {
        field: _find_column(columns, aliases)
        for field, aliases in BOM_COLUMN_ALIASES.items()
    }

    results: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        row_data = row.to_dict()
        sku_code = _clean_text(row_data.get(key_columns["sku_code"]))
        if not sku_code:
            continue

        quantity = _parse_quantity(row_data.get(key_columns["quantity"])) or 1.0
        sku_name = _clean_text(row_data.get(key_columns["sku_name"]))
        description = _clean_text(row_data.get(key_columns["description"])) or sku_name

        results.append(
            {
                "sku_code": sku_code,
                "sku_name": sku_name,
                "description": description,
                "quantity": quantity,
            }
        )

    return results


def _parse_kv_line(line: str) -> dict[str, Any]:
    normalized = line.lower()
    fields: dict[str, Any] = {}
    if ":" in line:
        for part in re.split(r"[;,]\s*", line):
            if ":" not in part:
                continue
            key, value = part.split(":", 1)
            key = key.strip().lower()
            value = value.strip()
            if any(alias in key for alias in BOM_COLUMN_ALIASES["sku_code"]):
                fields["sku_code"] = value
            elif any(alias in key for alias in BOM_COLUMN_ALIASES["sku_name"]):
                fields["sku_name"] = value
            elif any(alias in key for alias in BOM_COLUMN_ALIASES["description"]):
                fields["description"] = value
            elif any(alias in key for alias in BOM_COLUMN_ALIASES["quantity"]):
                fields["quantity"] = _parse_quantity(value) or 1.0
    return fields


def parse_text(raw_text: str, lines: list[str] | None = None) -> list[dict[str, Any]]:
    content = raw_text or ""
    rows: list[dict[str, Any]] = []
    source_lines = lines if lines is not None else content.splitlines()

    for line in source_lines:
        text = str(line).strip()
        if not text:
            continue

        candidate = _parse_kv_line(text)
        if candidate.get("sku_code"):
            candidate.setdefault("description", candidate.get("sku_name"))
            candidate.setdefault("quantity", 1.0)
            rows.append(candidate)
            continue

        match = re.match(r"^(?P<sku>[A-Za-z0-9\-_/]+)\s+(.+?)\s+(?P<qty>\d+(?:\.\d+)?)$", text)
        if match:
            rows.append(
                {
                    "sku_code": match.group("sku").strip(),
                    "description": match.group(2).strip(),
                    "quantity": float(match.group("qty")),
                }
            )
            continue

        tokens = re.split(r"\s{2,}|\t", text)
        if len(tokens) >= 3:
            sku_code = _clean_text(tokens[0])
            quantity = _parse_quantity(tokens[-1])
            if sku_code and quantity is not None:
                rows.append(
                    {
                        "sku_code": sku_code,
                        "description": _clean_text(" ".join(tokens[1:-1])) or None,
                        "quantity": quantity,
                    }
                )
                continue

    return rows
