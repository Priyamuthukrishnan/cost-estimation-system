"""
app/api/upload.py
----------------
Upload endpoint for BOM / CAD ingestion, OCR extraction, AI structuring, and
persistent storage of extracted items.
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
)
from app.services import bom_parser, cad_parser, gemini_service, ocr_service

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
    description="Upload BOM/CAD documents, extract OCR text, structure the data, store BOM and CAD rows, and suggest prices using Gemini.",
)
def upload_bom_cad(
    rfq_id: uuid.UUID | None = Form(None),
    bom_file: UploadFile | None = File(None),
    cad_file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    if bom_file is None and cad_file is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one of bom_file or cad_file must be provided.",
        )

    rfq = _load_rfq(db, rfq_id)

    saved_files: list[dict[str, Any]] = []
    bom_rows: list[dict[str, Any]] = []
    cad_rows: list[dict[str, Any]] = []
    ai_suggestions: list[AISuggestion] = []
    doctrine_files: list[UploadedDocument] = []
    validation = {"matched_count": 0, "missing_in_bom": 0, "missing_in_cad": 0, "price_missing": 0}

    try:
        if bom_file is not None:
            payload = _save_upload(bom_file, rfq.id)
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
            if ext in {".xlsx", ".xls", ".csv"}:
                bom_rows = _parse_spreadsheet_bom(path)
            else:
                bom_rows, _ = _parse_ocr_bom(path)

        if cad_file is not None:
            payload = _save_upload(cad_file, rfq.id)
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
            if ext in {".pdf", ".png", ".jpg", ".jpeg"}:
                cad_rows, raw = _parse_ocr_cad(path)
            else:
                cad_rows = []

        # Persist BOM rows
        bom_items: list[BOMItem] = []
        for row in bom_rows:
            sku_code = str(row.get("sku_code") or "").strip()
            if not sku_code:
                continue

            description = str(row.get("description") or row.get("sku_name") or sku_code).strip()
            quantity = float(row.get("quantity") or 1.0)
            # Use price extracted from document if available (e.g. PDF price column)
            extracted_price = row.get("unit_price")
            if extracted_price is not None:
                try:
                    extracted_price = float(extracted_price)
                except (TypeError, ValueError):
                    extracted_price = None
            unit_price = None
            price_source = "BOM_UPLOAD"
            price_status = "PRICE_MISSING"
            suggested: dict = {}          # always defined; populated only when Gemini is called
            gemini_called = False

            sku_master_id = None
            sku_master = db.query(SKUMaster).filter(SKUMaster.sku_code == sku_code).first()
            if sku_master:
                sku_master_id = sku_master.id
                if sku_master.standard_price is not None:
                    unit_price = sku_master.standard_price
                    price_source = "DB"
                    price_status = "CONFIRMED"
            elif extracted_price is not None:
                # Price already in the BOM document – use it directly
                unit_price = extracted_price
                price_source = "BOM_DOC"
                price_status = "CONFIRMED"
            else:
                suggested = gemini_service.suggest_price(sku_code, row.get("sku_name"), description)
                gemini_called = True
                if suggested.get("suggested_price") is not None:
                    unit_price = suggested["suggested_price"]
                    price_source = "GEMINI_AI"
                    price_status = "GEMINI_SUGGESTED"

            total_price = None
            if unit_price is not None:
                total_price = quantity * unit_price

            item = BOMItem(
                rfq_id=rfq.id,
                sku_master_id=sku_master_id,
                sku_code=sku_code,
                description=description,
                quantity=quantity,
                unit_price=unit_price,
                total_price=total_price,
                extraction_source=ExtractionSource.OCR,
                ai_confidence=suggested.get("confidence_score") if gemini_called else None,
                is_accepted=True,
            )
            db.add(item)
            db.flush()
            bom_items.append(item)

            # Store AI suggestion when Gemini provided a price estimate (regardless of
            # whether it was accepted as unit_price), so the user can review it.
            if gemini_called and suggested.get("suggested_price") is not None:
                suggestion = AISuggestion(
                    rfq_id=rfq.id,
                    bom_item_id=item.id,
                    suggested_sku=sku_code,
                    suggested_description=description,
                    suggested_quantity=quantity,
                    suggested_unit_price=suggested["suggested_price"],
                    confidence_score=suggested.get("confidence_score") or 0.0,
                    reasoning=suggested.get("reason"),
                    status=SuggestionStatus.PENDING,
                )
                db.add(suggestion)
                ai_suggestions.append(suggestion)


        # Persist CAD rows
        cad_items: list[CADItem] = []
        for row in cad_rows:
            part_number = str(row.get("part_number") or "").strip()
            if not part_number:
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

        # Match BOM and CAD rows
        bom_index = {_normalize_key(item.sku_code): item for item in bom_items}
        cad_index = {_normalize_key(item.part_number): item for item in cad_items}
        for key in bom_index:
            if key in cad_index:
                validation["matched_count"] += 1
            else:
                validation["missing_in_cad"] += 1
        for key in cad_index:
            if key not in bom_index:
                validation["missing_in_bom"] += 1
        validation["price_missing"] = sum(1 for item in bom_items if item.unit_price is None)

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
                "is_accepted": item.is_accepted,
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
                "created_at": item.created_at.isoformat(),
            }
            for item in ai_suggestions
        ],
        "quotation_summary": None,
        "validation_summary": validation,
    }

    return response
