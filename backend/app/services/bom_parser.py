import re
from pathlib import Path
from typing import Any

import pandas as pd

BOM_COLUMN_ALIASES = {
    "sku_code": ["part number", "sku", "pn", "part_no", "partno", "item no", "item number", "part no"],
    "sku_name": ["part name", "sku name", "item", "component", "name"],
    "description": ["description", "details", "item description", "desc"],
    "quantity": ["qty", "quantity", "count"],
    "unit_price": ["price/each ($)", "price/each", "price", "unit price", "unit cost", "cost", "each"],
    "supplier": ["supplier", "vendor", "manufacturer", "mfr"],
}

# All column alias keys where a numeric price is the value
_PRICE_LIKE = {"unit_price"}
_SKU_PATTERN = re.compile(r"^[A-Za-z0-9][\w\-_/]{1,30}$")
_PRICE_PATTERN = re.compile(r"^\d+(\.\d+)?$")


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


# ---------------------------------------------------------------------------
# Grouped-lines parser: detects when the PDF was exported column-by-column
# (e.g. PyMuPDF text extraction from a table yields one field per line in
# column-major order).  We detect the header row, figure out how many columns
# there are, then consume data lines in groups of <n_cols>.
# ---------------------------------------------------------------------------

_KNOWN_HEADER_ALIASES: dict[str, str] = {}
for _field, _aliases in BOM_COLUMN_ALIASES.items():
    for _alias in _aliases:
        _KNOWN_HEADER_ALIASES[_alias.lower()] = _field


def _detect_header_block(lines: list[str]) -> tuple[int, list[str]] | None:
    """Return (start_index, [field_name, ...]) if a header block is detected.

    A header block is a consecutive sequence of lines where each line matches a
    known BOM column alias.  We accept blocks of 2–8 columns.
    """
    for start in range(min(20, len(lines))):
        # Try to grow a header block from `start`
        block: list[str] = []
        field_names: list[str] = []
        for j in range(start, min(start + 8, len(lines))):
            norm = _normalize_column(lines[j])
            if norm in _KNOWN_HEADER_ALIASES:
                block.append(lines[j])
                field_names.append(_KNOWN_HEADER_ALIASES[norm])
            else:
                break
        if len(block) >= 2 and "sku_code" in field_names:
            return (start + len(block), field_names)
    return None


def _parse_grouped_lines(
    lines: list[str], first_data_index: int, field_names: list[str]
) -> list[dict[str, Any]]:
    """Parse data lines dynamically to handle both 3-line and 4-line items."""
    data_lines = [l.strip() for l in lines[first_data_index:] if l.strip()]
    rows: list[dict[str, Any]] = []

    price_pattern = re.compile(r"^(.*?)\s*(\d+(?:\.\d+)?)$")
    
    idx = 0
    while idx < len(data_lines):
        sku_code = data_lines[idx]
        idx += 1
        
        # Skip headers and page numbers
        lower_sku = sku_code.lower()
        if (
            lower_sku in ["part number", "description", "supplier", "price/each ($)", "price/each", "price", "page"]
            or lower_sku.startswith("page ")
            or re.match(r"^page\s*\d+$", lower_sku)
        ):
            continue
            
        if idx >= len(data_lines):
            break
            
        description = data_lines[idx]
        idx += 1
        
        # Skip if description is header
        lower_desc = description.lower()
        if (
            lower_desc in ["part number", "description", "supplier", "price/each ($)", "price/each", "price", "page"]
            or lower_desc.startswith("page ")
            or re.match(r"^page\s*\d+$", lower_desc)
        ):
            continue
            
        if idx >= len(data_lines):
            rows.append({
                "sku_code": sku_code,
                "description": description,
                "quantity": 1.0
            })
            break
            
        third_line = data_lines[idx]
        
        # Check if third_line ends with a price
        match = price_pattern.match(third_line)
        if match:
            supplier_part = match.group(1).strip()
            price_str = match.group(2).strip()
            unit_price = float(price_str)
            
            rows.append({
                "sku_code": sku_code,
                "description": f"{description} ({supplier_part})" if supplier_part else description,
                "quantity": 1.0,
                "unit_price": unit_price
            })
            idx += 1
        else:
            supplier = third_line
            idx += 1
            
            unit_price = None
            if idx < len(data_lines):
                fourth_line = data_lines[idx]
                price_match = re.search(r"\d+(?:\.\d+)?", fourth_line)
                if price_match:
                    unit_price = float(price_match.group(0))
                    idx += 1
                
            rows.append({
                "sku_code": sku_code,
                "description": f"{description} ({supplier})" if supplier else description,
                "quantity": 1.0,
                "unit_price": unit_price
            })

    return rows


def parse_text(raw_text: str, lines: list[str] | None = None) -> list[dict[str, Any]]:
    """Parse raw text / line list into a list of BOM item dicts.

    Strategy (in order):
    1. Grouped-lines detection  – handles column-major PDF text extraction.
    2. Key-value parsing        – lines like "Part Number: ABC, Qty: 2".
    3. Regex row match          – "<SKU> <description> <qty>" on one line.
    4. Tab/space-delimited      – 3+ tokens separated by 2+ spaces or tabs.
    """
    content = raw_text or ""
    source_lines = lines if lines is not None else content.splitlines()
    cleaned: list[str] = [str(l).strip() for l in source_lines if str(l).strip()]

    # ── Strategy 1: grouped-lines (column-major PDF export) ──────────────────
    header_result = _detect_header_block(cleaned)
    if header_result is not None:
        first_data_index, field_names = header_result
        rows = _parse_grouped_lines(cleaned, first_data_index, field_names)
        if rows:
            return rows

    # ── Strategies 2-4: line-by-line fallback ────────────────────────────────
    rows = []
    for line in cleaned:
        text = line

        # Strategy 2: key-value
        candidate = _parse_kv_line(text)
        if candidate.get("sku_code"):
            candidate.setdefault("description", candidate.get("sku_name"))
            candidate.setdefault("quantity", 1.0)
            rows.append(candidate)
            continue

        # Strategy 3: "<SKU> <description words> <qty>" all on one line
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

        # Strategy 4: tab / multi-space delimited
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
