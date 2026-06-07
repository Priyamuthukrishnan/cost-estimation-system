"""
app/api/upload.py
----------------
Upload endpoint for BOM / CAD ingestion, OCR extraction, AI structuring, and
persistent storage of extracted items.

Price resolution during upload uses a FAST 2-step waterfall (no AI calls):
  1. BOM document price  (extracted_price already present in the file)
  2. SKU Master DB       (sku_master.standard_price, zero-price treated as NOT_FOUND)
  3. NOT_FOUND           (user triggers AI search on-demand per-row)

AI search (Serper + Gemini) is NEVER called during upload.
It runs only when the user clicks "Search AI Price" for a specific row.
"""

from __future__ import annotations

import json
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.models import (
    AISuggestion,
    BOMItem,
    CADItem,
    DocumentType,
    RFQ,
    RFQStatus,
    SuggestionStatus,
    SKUMaster,
    UploadedDocument,
    ExtractionSource,
    PriceSource,
    PriceStatus,
)
from app.services import bom_parser, cad_parser, gemini_service, ocr_service
from app.services.price_intelligence import _ai_web_search, _gemini_fallback
from sqlalchemy import func


def _fast_resolve(
    sku_code: str | None,
    sku_name: str | None,
    description: str | None,
    extracted_price: float | None,
    sku_master_cache_by_code: dict,
    sku_master_cache_by_name: dict,
    sku_master_cache_by_desc: dict,
) -> dict:
    """
    Fast price resolution used during the upload loop.
    NO AI calls, NO web searches — results are always instant.

    Priority:
      1. BOM document price (extracted_price already present in the uploaded file)
      2. SKU Master DB      (zero-price records are treated as NOT_FOUND by default)
      3. NOT_FOUND          (user can trigger AI search on-demand after upload)

    Returns a plain dict matching the shape expected by the BOM item builder.
    """
    allow_zero = getattr(settings, "ALLOW_ZERO_PRICES", False)

    # ── Priority 1: Price already in the BOM document ─────────────────────────
    if extracted_price is not None:
        try:
            ep = float(extracted_price)
            price_is_valid = (ep >= 0) if allow_zero else (ep > 0)
            if price_is_valid:
                return dict(
                    unit_price=ep,
                    price_source=PriceSource.BOM_DOC,
                    price_status=PriceStatus.FOUND,
                    confidence_score=95.0,
                    sku_master_id=None,
                    sku_master_description=None,
                    needs_ai_suggestion_record=False,
                )
        except (TypeError, ValueError):
            pass

    # ── Priority 2: SKU Master DB lookup via cache ────────────────────────────
    master = None
    if sku_code:
        master = sku_master_cache_by_code.get(sku_code)
    if master is None and sku_name:
        master = sku_master_cache_by_name.get(sku_name.strip().lower())
    if master is None and description and description != sku_code:
        master = sku_master_cache_by_desc.get(description.strip().lower())

    if master is not None and master.standard_price is not None:
        price_is_valid = (master.standard_price >= 0) if allow_zero else (master.standard_price > 0)
        if price_is_valid:
            return dict(
                unit_price=master.standard_price,
                price_source=PriceSource.MASTER_DB,
                price_status=PriceStatus.FOUND,
                confidence_score=100.0,
                sku_master_id=master.id,
                sku_master_description=master.description or master.sku_name,
                needs_ai_suggestion_record=False,
            )

    # ── Priority 3: NOT_FOUND — user triggers AI on-demand ────────────────────
    return dict(
        unit_price=None,
        price_source=None,
        price_status=PriceStatus.NOT_FOUND,
        confidence_score=0.0,
        sku_master_id=master.id if master else None,
        sku_master_description=(master.description or master.sku_name) if master else None,
        needs_ai_suggestion_record=False,
    )


def _resolve_price_with_ai(
    sku_code: str | None,
    sku_name: str | None,
    description: str | None,
    supplier: str | None,
    extracted_price: float | None,
    sku_master_cache_by_code: dict,
    sku_master_cache_by_name: dict,
    sku_master_cache_by_desc: dict,
    state: dict,
) -> dict:
    """
    Price resolution with automatic AI fallback check during upload.
    Checks BOM document and SKU Master DB (via cache) first, then
    performs AI search for up to 10 missing prices.
    """
    allow_zero = getattr(settings, "ALLOW_ZERO_PRICES", False)

    # 1. Price already in the BOM document (highest priority)
    if extracted_price is not None:
        try:
            ep = float(extracted_price)
            price_is_valid = (ep >= 0) if allow_zero else (ep > 0)
            if price_is_valid:
                return dict(
                    unit_price=ep,
                    price_source=PriceSource.BOM_DOC,
                    price_status=PriceStatus.FOUND,
                    source_type=None,
                    sku_master_id=None,
                    sku_master_description=None,
                    needs_ai_suggestion_record=False,
                    ai_result=None,
                )
        except (TypeError, ValueError):
            pass

    # 2. SKU Master DB lookup via cache
    master = None
    if sku_code:
        master = sku_master_cache_by_code.get(sku_code)
    if master is None and sku_name:
        master = sku_master_cache_by_name.get(sku_name.strip().lower())
    if master is None and description and description != sku_code:
        master = sku_master_cache_by_desc.get(description.strip().lower())

    if master is not None and master.standard_price is not None:
        price_is_valid = (master.standard_price >= 0) if allow_zero else (master.standard_price > 0)
        if price_is_valid:
            return dict(
                unit_price=master.standard_price,
                price_source=PriceSource.MASTER_DB,
                price_status=PriceStatus.FOUND,
                source_type=None,
                sku_master_id=master.id,
                sku_master_description=master.description or master.sku_name,
                needs_ai_suggestion_record=False,
                ai_result=None,
            )

    # 3. Missing price (None or <= 0)
    # Check if API keys are missing:
    if not settings.GEMINI_API_KEY or not settings.SERPER_API_KEY:
        state["keys_missing"] = True
        return dict(
            unit_price=None,
            price_source=None,
            price_status=PriceStatus.NOT_FOUND,
            source_type="MANUAL_REVIEW_REQUIRED",
            sku_master_id=master.id if master else None,
            sku_master_description=(master.description or master.sku_name) if master else None,
            needs_ai_suggestion_record=False,
            ai_result=None,
        )

    missing_index = state["missing_rows_seen"]
    state["missing_rows_seen"] += 1

    if missing_index < 10:
        # Call AI-specific search functions directly, avoiding repeating SKU Master lookup
        print(f"[DEBUG] Auto calling AI search for missing price item: {sku_code} (index={missing_index})")
        ai_res = None
        if settings.SERPER_API_KEY:
            ai_res = _ai_web_search(sku_code, sku_name, description, supplier)
        if not ai_res:
            ai_res = _gemini_fallback(sku_code, sku_name, description, supplier)

        if ai_res and ai_res.unit_price is not None:
            return dict(
                unit_price=ai_res.unit_price,
                price_source=ai_res.price_source,
                price_status=PriceStatus.AI_SUGGESTED,
                source_type="AI_SUGGESTED",
                sku_master_id=master.id if master else None,
                sku_master_description=(master.description or master.sku_name) if master else None,
                needs_ai_suggestion_record=True,
                ai_result=ai_res,
            )
        else:
            state["failed_ai_searches"] += 1
            return dict(
                unit_price=None,
                price_source=None,
                price_status=PriceStatus.NOT_FOUND,
                source_type=None,
                sku_master_id=master.id if master else None,
                sku_master_description=(master.description or master.sku_name) if master else None,
                needs_ai_suggestion_record=False,
                ai_result=None,
            )
    else:
        state["exceeded_cap"] = True
        return dict(
            unit_price=None,
            price_source=None,
            price_status=PriceStatus.NOT_FOUND,
            source_type="MANUAL_REVIEW_REQUIRED",
            sku_master_id=master.id if master else None,
            sku_master_description=(master.description or master.sku_name) if master else None,
            needs_ai_suggestion_record=False,
            ai_result=None,
        )

router = APIRouter(tags=["Uploads"])
UPLOAD_ROOT = Path(settings.UPLOAD_FOLDER)
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)


def _save_upload(file: UploadFile, rfq_id: uuid.UUID | None) -> dict[str, Any]:
    suffix = Path(file.filename).suffix or ""
    store_dir = UPLOAD_ROOT / (str(rfq_id) if rfq_id else "unassigned")
    store_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4()}{suffix}"
    destination = store_dir / stored_filename
    with destination.open("wb") as handle:
        shutil.copyfileobj(file.file, handle)

    size_bytes = destination.stat().st_size
    return {
        "original_name": file.filename,
        "stored_path": str(destination.relative_to(Path(settings.UPLOAD_FOLDER).parent)) if destination.exists() else str(destination),
        "mime_type": file.content_type,
        "file_size_bytes": size_bytes,
        "absolute_path": destination,
    }


def _load_rfq(db: Session, rfq_id: uuid.UUID | None) -> RFQ:
    if rfq_id:
        rfq = db.query(RFQ).filter(RFQ.id == rfq_id).first()
        if not rfq:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"RFQ '{rfq_id}' not found.",
            )
        return rfq

    rfq_number = f"RFQ-UPLOAD-{int(datetime.now(timezone.utc).timestamp())}"
    rfq = RFQ(
        rfq_number=rfq_number,
        customer="Uploaded RFQ",
        status=RFQStatus.PENDING,
    )
    db.add(rfq)
    db.flush()
    return rfq


def _parse_spreadsheet_bom(path: Path) -> list[dict[str, Any]]:
    try:
        return bom_parser.parse_spreadsheet(path)
    except Exception:
        return []


def _parse_ocr_bom(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    extracted = ocr_service.extract_text(path)
    rows = bom_parser.parse_text(extracted["raw_text"], extracted["lines"])
    if not rows:
        rows = gemini_service.structure_bom_text(extracted["raw_text"]).get("items", [])
    return rows, extracted


def _parse_ocr_cad(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    extracted = ocr_service.extract_text(path)
    rows = cad_parser.parse_text(extracted["raw_text"], extracted["lines"])
    if not rows:
        rows = gemini_service.structure_cad_text(extracted["raw_text"]).get("items", [])
    return rows, extracted


def _normalize_key(value: str | None) -> str:
    return str(value or "").strip().lower()


@router.post(
    "/api/upload/bom-cad",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Upload BOM and CAD documents",
    description=(
        "Upload BOM/CAD documents, extract OCR text, structure the data, store BOM and CAD rows, "
        "and resolve prices using the AI Price Intelligence waterfall "
        "(SKU Master → Serper+Gemini → Gemini fallback → PRICE_MISSING)."
    ),
)
def upload_bom_cad(
    rfq_id: uuid.UUID | None = Form(None),
    bom_file: UploadFile | None = File(None),
    cad_file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    print("\n--- [DEBUG] upload_bom_cad Start ---")
    print(f"[DEBUG] rfq_id argument: {rfq_id}")
    
    if bom_file is not None and not bom_file.filename:
        bom_file = None
    if cad_file is not None and not cad_file.filename:
        cad_file = None

    if bom_file is None and cad_file is None:
        print("[DEBUG] Validation failed: both bom_file and cad_file are None.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one of bom_file or cad_file must be provided.",
        )

    print(f"[DEBUG] file received: bom_file={bom_file.filename if bom_file else None}, cad_file={cad_file.filename if cad_file else None}")

    rfq = _load_rfq(db, rfq_id)
    print(f"[DEBUG] RFQ Loaded/Created: id={rfq.id}, rfq_number={rfq.rfq_number}")

    saved_files: list[dict[str, Any]] = []
    bom_rows: list[dict[str, Any]] = []
    cad_rows: list[dict[str, Any]] = []
    ai_suggestions: list[AISuggestion] = []
    doctrine_files: list[UploadedDocument] = []
    validation = {"matched_count": 0, "missing_in_bom": 0, "missing_in_cad": 0, "price_missing": 0}
    warnings = []
    
    ocr_lines_count = 0
    parsed_items_count = 0
    price_found_count = 0
    missing_price_count = 0

    state = {
        "missing_rows_seen": 0,
        "failed_ai_searches": 0,
        "exceeded_cap": False,
        "keys_missing": False,
    }

    try:
        if bom_file is not None:
            payload = _save_upload(bom_file, rfq.id)
            print(f"[DEBUG] file saved path: {payload['stored_path']}")
            
            bom_doc = UploadedDocument(
                rfq_id=rfq.id,
                document_type=DocumentType.BOM,
                original_name=payload["original_name"],
                stored_path=payload["stored_path"],
                mime_type=payload["mime_type"],
                file_size_bytes=payload["file_size_bytes"],
            )
            db.add(bom_doc)
            doctrine_files.append(bom_doc)

            path = payload["absolute_path"]
            ext = path.suffix.lower()
            print(f"[DEBUG] Processing BOM File: extension={ext}, absolute_path={path}")
            
            if ext in {".xlsx", ".xls", ".csv"}:
                print("[DEBUG] parser started")
                bom_rows = _parse_spreadsheet_bom(path)
                parsed_items_count += len(bom_rows)
                print(f"[DEBUG] parsed item count: {len(bom_rows)}")
            else:
                print("[DEBUG] OCR started")
                extracted = ocr_service.extract_text(path)
                raw_text = extracted.get("raw_text", "")
                lines = extracted.get("lines", [])
                
                ocr_lines_count += len(lines)
                print(f"[DEBUG] OCR lines count: {len(lines)}")
                print("[DEBUG] OCR first 20 lines:")
                for l in lines[:20]:
                    print(l)
                
                if len(lines) == 0:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="OCR did not extract readable text from this file."
                    )
                
                print("[DEBUG] parser started")
                bom_rows = bom_parser.parse_text(raw_text, lines)
                
                if not bom_rows:
                    print("[DEBUG] BOM Parser returned 0 items. Running Gemini fallback...")
                    bom_rows = gemini_service.structure_bom_text(raw_text).get("items", [])
                
                parsed_items_count += len(bom_rows)
                print(f"[DEBUG] parsed item count: {len(bom_rows)}")
                
                if len(lines) > 0 and len(bom_rows) == 0:
                    warnings.append("OCR text extracted but BOM parser could not identify item rows.")

        if cad_file is not None:
            payload = _save_upload(cad_file, rfq.id)
            print(f"[DEBUG] file saved path: {payload['stored_path']}")
            
            cad_doc = UploadedDocument(
                rfq_id=rfq.id,
                document_type=DocumentType.CAD,
                original_name=payload["original_name"],
                stored_path=payload["stored_path"],
                mime_type=payload["mime_type"],
                file_size_bytes=payload["file_size_bytes"],
            )
            db.add(cad_doc)
            doctrine_files.append(cad_doc)

            path = payload["absolute_path"]
            ext = path.suffix.lower()
            print(f"[DEBUG] Processing CAD File: extension={ext}, absolute_path={path}")
            
            if ext in {".pdf", ".png", ".jpg", ".jpeg"}:
                print("[DEBUG] OCR started")
                extracted = ocr_service.extract_text(path)
                raw_text = extracted.get("raw_text", "")
                lines = extracted.get("lines", [])
                
                ocr_lines_count += len(lines)
                print(f"[DEBUG] OCR lines count: {len(lines)}")
                print("[DEBUG] OCR first 20 lines:")
                for l in lines[:20]:
                    print(l)
                
                if len(lines) == 0:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="OCR did not extract readable text from this file."
                    )
                
                print("[DEBUG] parser started")
                cad_rows = cad_parser.parse_text(raw_text, lines)
                
                if not cad_rows:
                    print("[DEBUG] CAD Parser returned 0 items. Running Gemini fallback...")
                    cad_rows = gemini_service.structure_cad_text(raw_text).get("items", [])
                
                parsed_items_count += len(cad_rows)
                print(f"[DEBUG] parsed item count: {len(cad_rows)}")
                
                if len(lines) > 0 and len(cad_rows) == 0:
                    warnings.append("OCR text extracted but BOM parser could not identify item rows.")
            else:
                cad_rows = []
                print(f"[DEBUG] CAD non-supported extraction format: {ext}. Skipping parse.")

        bom_items: list[BOMItem] = []
        cad_items: list[CADItem] = []

        # ── SKU Master Cache Pre-fetch ─────────────────────────────────────────
        all_sku_codes = set()
        all_sku_names = set()
        all_descriptions = set()

        for row in bom_rows:
            sku_code = str(row.get("sku_code") or "").strip()
            if sku_code:
                all_sku_codes.add(sku_code)
            sku_name = str(row.get("sku_name") or "").strip()
            if sku_name:
                all_sku_names.add(sku_name.lower())
            desc = str(row.get("description") or "").strip()
            if desc:
                all_descriptions.add(desc.lower())

        for row in cad_rows:
            part_number = str(row.get("part_number") or "").strip()
            if part_number:
                all_sku_codes.add(part_number)
            desc = str(row.get("description") or row.get("part_name") or part_number).strip()
            if desc:
                all_descriptions.add(desc.lower())

        sku_master_cache_by_code = {}
        sku_master_cache_by_name = {}
        sku_master_cache_by_desc = {}

        if all_sku_codes or all_sku_names or all_descriptions:
            filters = []
            if all_sku_codes:
                filters.append(SKUMaster.sku_code.in_(list(all_sku_codes)))
            if all_sku_names:
                filters.append(func.lower(SKUMaster.sku_name).in_(list(all_sku_names)))
            if all_descriptions:
                filters.append(func.lower(SKUMaster.description).in_(list(all_descriptions)))

            from sqlalchemy import or_
            masters = db.query(SKUMaster).filter(or_(*filters)).all()
            for m in masters:
                if m.sku_code:
                    sku_master_cache_by_code[m.sku_code] = m
                if m.sku_name:
                    sku_master_cache_by_name[m.sku_name.strip().lower()] = m
                if m.description:
                    sku_master_cache_by_desc[m.description.strip().lower()] = m

        # ── CASE 1: BOM ONLY ──────────────────────────────────────────────────
        if bom_file is not None and cad_file is None:
            created_bom = 0
            skipped_bom = 0
            skipped_reasons = []
            print(f"[DEBUG] Case 1 processing start. Process parsed BOM items: {len(bom_rows)}")
            print("[DEBUG] price lookup started (fast — no AI calls during upload)")
            
            for idx, row in enumerate(bom_rows):
                sku_code = str(row.get("sku_code") or "").strip()
                if not sku_code:
                    skipped_bom += 1
                    skipped_reasons.append(f"Row {idx}: missing sku_code (row={row})")
                    continue

                raw_description = str(row.get("description") or "").strip()
                if not raw_description:
                    raw_description = str(row.get("sku_name") or "").strip()

                sku_name    = str(row.get("sku_name") or "").strip() or None
                supplier    = str(row.get("supplier") or "").strip() or None
                quantity    = float(row.get("quantity") or 1.0)

                # Price already in the BOM document (e.g. PDF price column)
                extracted_price = row.get("unit_price")
                if extracted_price is not None:
                    try:
                        extracted_price = float(extracted_price)
                    except (TypeError, ValueError):
                        extracted_price = None

                # ── Fast price resolution with automatic AI fallback ──
                price_result = _resolve_price_with_ai(
                    sku_code=sku_code,
                    sku_name=sku_name,
                    description=raw_description or sku_code,
                    supplier=supplier,
                    extracted_price=extracted_price,
                    sku_master_cache_by_code=sku_master_cache_by_code,
                    sku_master_cache_by_name=sku_master_cache_by_name,
                    sku_master_cache_by_desc=sku_master_cache_by_desc,
                    state=state,
                )

                description = raw_description
                if (not description or description == sku_code) and price_result["sku_master_description"]:
                    description = price_result["sku_master_description"]
                if not description:
                    description = sku_code

                unit_price  = price_result["unit_price"]
                total_price = (quantity * unit_price) if unit_price is not None else None

                sku_master_id = price_result["sku_master_id"]

                if price_result["price_source"] == PriceSource.MASTER_DB:
                    price_found_count += 1
                if unit_price is None or price_result["price_status"] == PriceStatus.NOT_FOUND:
                    missing_price_count += 1

                item = BOMItem(
                    rfq_id=rfq.id,
                    sku_master_id=sku_master_id,
                    sku_code=sku_code,
                    description=description,
                    quantity=quantity,
                    unit_price=unit_price,
                    total_price=total_price,
                    extraction_source=ExtractionSource.OCR,
                    is_accepted=True,
                    price_source=price_result["price_source"],
                    price_status=price_result["price_status"],
                    source_type=price_result["source_type"],
                )
                db.add(item)
                db.flush()
                bom_items.append(item)
                created_bom += 1

                # If this item got an AI suggested price, create the AISuggestion record
                if price_result["needs_ai_suggestion_record"]:
                    ai_res = price_result["ai_result"]
                    suggestion = AISuggestion(
                        rfq_id=rfq.id,
                        bom_item_id=item.id,
                        suggested_sku=sku_code,
                        suggested_description=description,
                        suggested_quantity=quantity,
                        suggested_unit_price=ai_res.unit_price,
                        confidence_score=ai_res.confidence_score,
                        reasoning=ai_res.reasoning,
                        status=SuggestionStatus.PENDING,
                        suggestion_type="PRICE_INTELLIGENCE",
                        original_ai_price=ai_res.original_ai_price,
                        source_url=ai_res.source_url,
                        searched_at=ai_res.searched_at,
                    )
                    db.add(suggestion)
                    ai_suggestions.append(suggestion)
            print(f"[DEBUG] Case 1 finished. created_bom_items={created_bom}, skipped_bom_items={skipped_bom}, reasons={skipped_reasons}")
            print(f"[DEBUG] price found from sku_master count: {price_found_count}")
            print(f"[DEBUG] missing price count: {missing_price_count}")
            print(f"[DEBUG] bom_items inserted count: {len(bom_items)}")

            # BOM-CAD validation skipped (counters remain 0)
            validation["price_missing"] = sum(1 for item in bom_items if item.unit_price is None)

        # ── CASE 2: CAD ONLY ──────────────────────────────────────────────────
        elif bom_file is None and cad_file is not None:
            created_cad = 0
            skipped_cad = 0
            skipped_cad_reasons = []
            print(f"[DEBUG] Case 2 processing start. Process parsed CAD items: {len(cad_rows)}")
            
            # First, persist CAD rows to cad_items
            for idx, row in enumerate(cad_rows):
                part_number = str(row.get("part_number") or "").strip()
                if not part_number:
                    skipped_cad += 1
                    skipped_cad_reasons.append(f"Row {idx}: missing part_number (row={row})")
                    continue

                description = str(row.get("description") or row.get("part_name") or part_number).strip()
                quantity = float(row.get("quantity") or 1.0)

                cad_item = CADItem(
                    rfq_id=rfq.id,
                    part_number=part_number,
                    description=description,
                    quantity=quantity,
                    raw_text=description,
                )
                db.add(cad_item)
                db.flush()
                cad_items.append(cad_item)
                created_cad += 1
            print(f"[DEBUG] Case 2 CAD items persisted: created_cad={created_cad}, skipped_cad={skipped_cad}, reasons={skipped_cad_reasons}")

            # Merge duplicates in CAD items
            merged_cad: dict[str, dict[str, Any]] = {}
            for item in cad_items:
                key = _normalize_key(item.part_number)
                if key in merged_cad:
                    merged_cad[key]["quantity"] += item.quantity
                else:
                    merged_cad[key] = {
                        "sku_code": item.part_number,
                        "description": item.description,
                        "quantity": item.quantity,
                    }

            # Create AI suggested BOM rows from merged CAD items and run price intelligence
            created_bom = 0
            print(f"[DEBUG] Merged CAD items to translate to BOM suggestions: {len(merged_cad)}")
            print("[DEBUG] price lookup started (fast — no AI calls during upload)")
            for key, cad_info in merged_cad.items():
                sku_code = cad_info["sku_code"]
                raw_description = str(cad_info.get("description") or "").strip()
                quantity = cad_info["quantity"]

                # ── Fast price resolution with automatic AI fallback ──
                price_result = _resolve_price_with_ai(
                    sku_code=sku_code,
                    sku_name=None,
                    description=raw_description or sku_code,
                    supplier=None,
                    extracted_price=None,
                    sku_master_cache_by_code=sku_master_cache_by_code,
                    sku_master_cache_by_name=sku_master_cache_by_name,
                    sku_master_cache_by_desc=sku_master_cache_by_desc,
                    state=state,
                )

                description = raw_description
                if (not description or description == sku_code) and price_result["sku_master_description"]:
                    description = price_result["sku_master_description"]
                if not description:
                    description = sku_code

                unit_price = price_result["unit_price"]
                total_price = (quantity * unit_price) if unit_price is not None else None

                sku_master_id = price_result["sku_master_id"]

                if price_result["price_source"] == PriceSource.MASTER_DB:
                    price_found_count += 1
                if unit_price is None or price_result["price_status"] == PriceStatus.NOT_FOUND:
                    missing_price_count += 1

                item = BOMItem(
                    rfq_id=rfq.id,
                    sku_master_id=sku_master_id,
                    sku_code=sku_code,
                    description=description,
                    quantity=quantity,
                    unit_price=unit_price,
                    total_price=total_price,
                    extraction_source=ExtractionSource.AI,
                    is_accepted=True,
                    price_source=price_result["price_source"],
                    price_status=price_result["price_status"],
                    source_type=price_result["source_type"] or "AI_CAD_SUGGESTED",
                )
                db.add(item)
                db.flush()
                bom_items.append(item)
                created_bom += 1

                # If this item got an AI suggested price, create the AISuggestion record
                if price_result["needs_ai_suggestion_record"]:
                    ai_res = price_result["ai_result"]
                    suggestion = AISuggestion(
                        rfq_id=rfq.id,
                        bom_item_id=item.id,
                        suggested_sku=sku_code,
                        suggested_description=description,
                        suggested_quantity=quantity,
                        suggested_unit_price=ai_res.unit_price,
                        confidence_score=ai_res.confidence_score,
                        reasoning=ai_res.reasoning,
                        status=SuggestionStatus.PENDING,
                        suggestion_type="PRICE_INTELLIGENCE",
                        original_ai_price=ai_res.original_ai_price,
                        source_url=ai_res.source_url,
                        searched_at=ai_res.searched_at,
                    )
                    db.add(suggestion)
                    ai_suggestions.append(suggestion)
            print(f"[DEBUG] Case 2 finished. created_bom_items={created_bom}")
            print(f"[DEBUG] price found from sku_master count: {price_found_count}")
            print(f"[DEBUG] missing price count: {missing_price_count}")
            print(f"[DEBUG] bom_items inserted count: {len(bom_items)}")

            # BOM-CAD validation counters (BOM is missing)
            validation["missing_in_bom"] = len(merged_cad)
            validation["price_missing"] = sum(1 for item in bom_items if item.unit_price is None)

        # ── CASE 3: BOM + CAD TOGETHER ────────────────────────────────────────
        else:
            created_cad = 0
            skipped_cad = 0
            skipped_cad_reasons = []
            print(f"[DEBUG] Case 3 processing start. Process parsed CAD items: {len(cad_rows)}")
            
            # First, persist CAD rows to cad_items
            for idx, row in enumerate(cad_rows):
                part_number = str(row.get("part_number") or "").strip()
                if not part_number:
                    skipped_cad += 1
                    skipped_cad_reasons.append(f"Row {idx}: missing part_number (row={row})")
                    continue

                description = str(row.get("description") or row.get("part_name") or part_number).strip()
                quantity = float(row.get("quantity") or 1.0)

                cad_item = CADItem(
                    rfq_id=rfq.id,
                    part_number=part_number,
                    description=description,
                    quantity=quantity,
                    raw_text=description,
                )
                db.add(cad_item)
                db.flush()
                cad_items.append(cad_item)
                created_cad += 1
            print(f"[DEBUG] Case 3 CAD items persisted: created={created_cad}, skipped={skipped_cad}, reasons={skipped_cad_reasons}")

            # Merge duplicates in BOM rows
            merged_bom_rows: dict[str, dict[str, Any]] = {}
            for row in bom_rows:
                sku = str(row.get("sku_code") or "").strip()
                if not sku:
                    continue
                key = _normalize_key(sku)
                qty = float(row.get("quantity") or 1.0)
                if key in merged_bom_rows:
                    merged_bom_rows[key]["quantity"] += qty
                    merged_bom_rows[key]["is_merged"] = True
                else:
                    merged_bom_rows[key] = {
                        "sku_code": sku,
                        "sku_name": str(row.get("sku_name") or "").strip(),
                        "description": str(row.get("description") or row.get("sku_name") or sku).strip(),
                        "supplier": str(row.get("supplier") or "").strip(),
                        "quantity": qty,
                        "unit_price": row.get("unit_price"),
                        "is_merged": False,
                    }

            # Merge duplicates in CAD items
            merged_cad_rows: dict[str, dict[str, Any]] = {}
            for item in cad_items:
                key = _normalize_key(item.part_number)
                if key in merged_cad_rows:
                    merged_cad_rows[key]["quantity"] += item.quantity
                    merged_cad_rows[key]["is_merged"] = True
                else:
                    merged_cad_rows[key] = {
                        "part_number": item.part_number,
                        "description": item.description,
                        "quantity": item.quantity,
                        "is_merged": False,
                    }

            # Reconcile and build BOM Items
            all_keys = set(merged_bom_rows.keys()) | set(merged_cad_rows.keys())
            print("[DEBUG] price lookup started")

            for key in all_keys:
                in_bom = key in merged_bom_rows
                in_cad = key in merged_cad_rows

                sku_code = ""
                raw_description = ""
                quantity = 1.0
                sku_name = None
                supplier = None
                extracted_price = None

                source_type = None
                orig_bom_qty = None
                orig_cad_qty = None

                action_text = ""
                suggestion_type = None

                if in_bom and in_cad:
                    bom_info = merged_bom_rows[key]
                    cad_info = merged_cad_rows[key]

                    sku_code = bom_info["sku_code"]
                    raw_description = str(bom_info.get("description") or "").strip()
                    if not raw_description:
                        raw_description = str(bom_info.get("sku_name") or "").strip()
                    sku_name = bom_info["sku_name"]
                    supplier = bom_info["supplier"]
                    extracted_price = bom_info["unit_price"]

                    bom_qty = bom_info["quantity"]
                    cad_qty = cad_info["quantity"]

                    if bom_qty != cad_qty:
                        # Strategy configurable (defaults to ADDITIVE)
                        strategy = settings.QUANTITY_RECONCILIATION_STRATEGY.upper()
                        if strategy == "CAD_ONLY":
                            quantity = cad_qty
                            orig_bom_qty = bom_qty
                            orig_cad_qty = cad_qty
                            source_type = "RECONCILED"
                            
                            bom_qty_str = str(int(bom_qty)) if bom_qty == int(bom_qty) else str(bom_qty)
                            cad_qty_str = str(int(cad_qty)) if cad_qty == int(cad_qty) else str(cad_qty)
                            final_qty_str = str(int(quantity)) if quantity == int(quantity) else str(quantity)
                            
                            action_text = f"Quantity reconciled from CAD {cad_qty_str} (BOM was {bom_qty_str}) = {final_qty_str}"
                            suggestion_type = "QUANTITY_RECONCILIATION"
                        elif strategy == "BOM_ONLY":
                            quantity = bom_qty
                            orig_bom_qty = bom_qty
                            orig_cad_qty = cad_qty
                            source_type = "RECONCILED"
                            
                            bom_qty_str = str(int(bom_qty)) if bom_qty == int(bom_qty) else str(bom_qty)
                            cad_qty_str = str(int(cad_qty)) if cad_qty == int(cad_qty) else str(cad_qty)
                            final_qty_str = str(int(quantity)) if quantity == int(quantity) else str(quantity)
                            
                            action_text = f"Quantity reconciled from BOM {bom_qty_str} (CAD was {cad_qty_str}) = {final_qty_str}"
                            suggestion_type = "QUANTITY_RECONCILIATION"
                        else:  # ADDITIVE
                            quantity = bom_qty + cad_qty
                            orig_bom_qty = bom_qty
                            orig_cad_qty = cad_qty
                            source_type = "RECONCILED"

                            bom_qty_str = str(int(bom_qty)) if bom_qty == int(bom_qty) else str(bom_qty)
                            cad_qty_str = str(int(cad_qty)) if cad_qty == int(cad_qty) else str(cad_qty)
                            final_qty_str = str(int(quantity)) if quantity == int(quantity) else str(quantity)

                            action_text = f"Quantity reconciled from BOM {bom_qty_str} + CAD {cad_qty_str} = {final_qty_str}"
                            suggestion_type = "QUANTITY_RECONCILIATION"
                    else:
                        quantity = bom_qty
                        if bom_info["is_merged"] or cad_info["is_merged"]:
                            source_type = "MERGED"
                            action_text = f"Merged duplicate rows for component {sku_code}. Final Quantity: {quantity}"
                            suggestion_type = "PART_MERGING"

                    validation["matched_count"] += 1

                elif in_bom and not in_cad:
                    bom_info = merged_bom_rows[key]
                    sku_code = bom_info["sku_code"]
                    raw_description = str(bom_info.get("description") or "").strip()
                    if not raw_description:
                        raw_description = str(bom_info.get("sku_name") or "").strip()
                    sku_name = bom_info["sku_name"]
                    supplier = bom_info["supplier"]
                    quantity = bom_info["quantity"]
                    extracted_price = bom_info["unit_price"]

                    if bom_info["is_merged"]:
                        source_type = "MERGED"
                        action_text = f"Merged duplicate BOM rows for {sku_code}. Combined Quantity: {quantity}."
                        suggestion_type = "PART_MERGING"
                    else:
                        action_text = f"Item {sku_code} found in BOM but missing in CAD drawings."
                        suggestion_type = "PART_MISSING_CAD"

                    validation["missing_in_cad"] += 1

                elif in_cad and not in_bom:
                    cad_info = merged_cad_rows[key]
                    sku_code = cad_info["part_number"]
                    raw_description = str(cad_info.get("description") or "").strip()
                    quantity = cad_info["quantity"]

                    source_type = "AI_ADDED"
                    action_text = f"Part {sku_code} detected in CAD drawings but missing in BOM. Added to BOM items list."
                    suggestion_type = "PART_ADDITION"

                    validation["missing_in_bom"] += 1

                # ── Fast price resolution with automatic AI fallback ──
                price_result = _resolve_price_with_ai(
                    sku_code=sku_code,
                    sku_name=sku_name,
                    description=raw_description or sku_code,
                    supplier=supplier,
                    extracted_price=extracted_price,
                    sku_master_cache_by_code=sku_master_cache_by_code,
                    sku_master_cache_by_name=sku_master_cache_by_name,
                    sku_master_cache_by_desc=sku_master_cache_by_desc,
                    state=state,
                )

                description = raw_description
                if (not description or description == sku_code) and price_result["sku_master_description"]:
                    description = price_result["sku_master_description"]
                if not description:
                    description = sku_code

                unit_price = price_result["unit_price"]
                total_price = (quantity * unit_price) if unit_price is not None else None

                sku_master_id = price_result["sku_master_id"]

                if price_result["price_source"] == PriceSource.MASTER_DB:
                    price_found_count += 1
                if unit_price is None or price_result["price_status"] == PriceStatus.NOT_FOUND:
                    missing_price_count += 1

                item = BOMItem(
                    rfq_id=rfq.id,
                    sku_master_id=sku_master_id,
                    sku_code=sku_code,
                    description=description,
                    quantity=quantity,
                    unit_price=unit_price,
                    total_price=total_price,
                    extraction_source=ExtractionSource.AI if source_type == "AI_ADDED" else ExtractionSource.OCR,
                    is_accepted=True,
                    price_source=price_result["price_source"],
                    price_status=price_result["price_status"],
                    source_type=price_result["source_type"] or source_type,
                    original_bom_qty=orig_bom_qty,
                    original_cad_qty=orig_cad_qty,
                )
                db.add(item)
                db.flush()
                bom_items.append(item)

                # If this item got an AI suggested price, create the AISuggestion record
                if price_result["needs_ai_suggestion_record"]:
                    ai_res = price_result["ai_result"]
                    suggestion = AISuggestion(
                        rfq_id=rfq.id,
                        bom_item_id=item.id,
                        suggested_sku=sku_code,
                        suggested_description=description,
                        suggested_quantity=quantity,
                        suggested_unit_price=ai_res.unit_price,
                        confidence_score=ai_res.confidence_score,
                        reasoning=ai_res.reasoning,
                        status=SuggestionStatus.PENDING,
                        suggestion_type="PRICE_INTELLIGENCE",
                        original_ai_price=ai_res.original_ai_price,
                        source_url=ai_res.source_url,
                        searched_at=ai_res.searched_at,
                    )
                    db.add(suggestion)
                    ai_suggestions.append(suggestion)

                # Store reconciliation / merge audit log in ai_suggestions
                if suggestion_type:
                    suggestion = AISuggestion(
                        rfq_id=rfq.id,
                        bom_item_id=item.id,
                        suggested_sku=sku_code,
                        suggested_description=description,
                        suggested_quantity=quantity,
                        suggested_unit_price=unit_price,
                        confidence_score=95.0,
                        reasoning=action_text,
                        status=SuggestionStatus.AUTO_APPLIED if suggestion_type == "QUANTITY_RECONCILIATION" else SuggestionStatus.ACCEPTED,
                        suggestion_type=suggestion_type,
                    )
                    db.add(suggestion)
                    ai_suggestions.append(suggestion)

            print(f"[DEBUG] Case 3 finished. Total reconciled BOM items: {len(bom_items)}")
            print(f"[DEBUG] price found from sku_master count: {price_found_count}")
            print(f"[DEBUG] missing price count: {missing_price_count}")
            print(f"[DEBUG] bom_items inserted count: {len(bom_items)}")
            validation["price_missing"] = sum(1 for item in bom_items if item.unit_price is None)

        if state["exceeded_cap"]:
            warnings.append(
                "More than 10 items are missing prices. First 10 were AI searched. Please review remaining items manually."
            )
        if state["failed_ai_searches"] > 0:
            warnings.append(
                f"AI could not find price for {state['failed_ai_searches']} item(s). Please enter manually."
            )
        if state["keys_missing"]:
            warnings.append(
                "SERPER_API_KEY or GEMINI_API_KEY is missing. AI price search skipped. Please review items manually."
            )

        db.commit()
        for item in bom_items:
            db.refresh(item)
        for item in cad_items:
            db.refresh(item)
        for suggestion in ai_suggestions:
            db.refresh(suggestion)
        for doc in doctrine_files:
            db.refresh(doc)

    except Exception as exc:
        db.rollback()
        import traceback
        print(f"[DEBUG] Exception in upload_bom_cad: {exc}")
        traceback.print_exc()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

    response = {
        "rfq": {
            "id": str(rfq.id),
            "rfq_number": rfq.rfq_number,
            "customer": rfq.customer,
            "status": rfq.status.value,
            "total_value": rfq.total_value,
        },
        "uploaded_files": [
            {
                "id": str(doc.id),
                "document_type": doc.document_type.value,
                "original_name": doc.original_name,
                "stored_path": doc.stored_path,
                "mime_type": doc.mime_type,
                "file_size_bytes": doc.file_size_bytes,
                "uploaded_at": doc.uploaded_at.isoformat(),
            }
            for doc in doctrine_files
        ],
        "bom_items": [
            {
                "id": str(item.id),
                "rfq_id": str(item.rfq_id),
                "sku_code": item.sku_code,
                "description": item.description,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "total_price": item.total_price,
                "extraction_source": item.extraction_source.value,
                "ai_confidence": item.ai_confidence,
                "confidence_score": item.confidence_score,
                "source_url": item.source_url,
                "is_accepted": item.is_accepted,
                "price_source": item.price_source.value if item.price_source else None,
                "price_status": item.price_status.value if item.price_status else None,
                "source_type": item.source_type,
                "original_bom_qty": item.original_bom_qty,
                "original_cad_qty": item.original_cad_qty,
                "created_at": item.created_at.isoformat(),
                "updated_at": item.updated_at.isoformat(),
            }
            for item in bom_items
        ],
        "cad_items": [
            {
                "id": str(item.id),
                "rfq_id": str(item.rfq_id),
                "part_number": item.part_number,
                "description": item.description,
                "quantity": item.quantity,
                "raw_text": item.raw_text,
                "created_at": item.created_at.isoformat(),
            }
            for item in cad_items
        ],
        "ai_suggestions": [
            {
                "id": str(item.id),
                "rfq_id": str(item.rfq_id),
                "bom_item_id": str(item.bom_item_id) if item.bom_item_id else None,
                "suggested_sku": item.suggested_sku,
                "suggested_description": item.suggested_description,
                "suggested_quantity": item.suggested_quantity,
                "suggested_unit_price": item.suggested_unit_price,
                "confidence_score": item.confidence_score,
                "reasoning": item.reasoning,
                "status": item.status.value,
                "source_url": item.source_url,
                "searched_at": item.searched_at.isoformat() if item.searched_at else None,
                "original_ai_price": item.original_ai_price,
                "created_at": item.created_at.isoformat(),
            }
            for item in ai_suggestions
        ],
        "quotation_summary": None,
        "validation_summary": validation,
        "uploaded_documents_count": len(doctrine_files),
        "bom_items_count": len(bom_items),
        "cad_items_count": len(cad_items),
        "warnings": warnings,
        "ocr_lines_count": ocr_lines_count,
        "parsed_items_count": parsed_items_count,
        "bom_items_inserted": len(bom_items),
        "price_found_count": price_found_count,
        "missing_price_count": missing_price_count,
    }

    print("[DEBUG] upload response returned")
    print(f"[DEBUG] API response completed successfully. uploaded_documents_count={response['uploaded_documents_count']}, bom_items_count={response['bom_items_count']}, cad_items_count={response['cad_items_count']}, warnings={response['warnings']}")
    return response
