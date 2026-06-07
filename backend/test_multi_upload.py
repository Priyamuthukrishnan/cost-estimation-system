import os
import sys
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

# Ensure the backend package is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from main import app
from app.db.database import SessionLocal
from app.models import RFQ, BOMItem, CADItem, AISuggestion, UploadedDocument


class TestMultiUpload(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.db = SessionLocal()
        # Create a test RFQ
        self.rfq = RFQ(rfq_number="TEST-RFQ-999", customer="Test Customer")
        self.db.add(self.rfq)
        self.db.commit()
        self.db.refresh(self.rfq)

    def tearDown(self):
        # Clean up test database entries
        self.db.query(AISuggestion).filter(AISuggestion.rfq_id == self.rfq.id).delete()
        self.db.query(BOMItem).filter(BOMItem.rfq_id == self.rfq.id).delete()
        self.db.query(CADItem).filter(CADItem.rfq_id == self.rfq.id).delete()
        self.db.query(UploadedDocument).filter(UploadedDocument.rfq_id == self.rfq.id).delete()
        self.db.query(RFQ).filter(RFQ.id == self.rfq.id).delete()
        self.db.commit()
        self.db.close()

    @patch("app.api.upload.ocr_service.extract_text")
    def test_case1_bom_only(self, mock_extract):
        # Mock OCR output for BOM
        mock_extract.return_value = {
            "raw_text": "part_no: NUT-12; quantity: 2; description: Hex Nut\npart_no: BOLT-5; quantity: 5; description: Bolt",
            "lines": ["part_no: NUT-12; quantity: 2; description: Hex Nut", "part_no: BOLT-5; quantity: 5; description: Bolt"],
        }

        # POST upload with BOM only
        files = {
            "bom_file": ("test_bom.pdf", b"dummy_bom_content", "application/pdf"),
        }
        data = {
            "rfq_id": str(self.rfq.id),
        }
        resp = self.client.post("/api/upload/bom-cad", data=data, files=files)
        self.assertEqual(resp.status_code, 201)

        json_data = resp.json()
        self.assertEqual(len(json_data["bom_items"]), 2)
        self.assertEqual(len(json_data["cad_items"]), 0)

        # Check BOM items in DB
        items = self.db.query(BOMItem).filter(BOMItem.rfq_id == self.rfq.id).all()
        self.assertEqual(len(items), 2)
        self.assertIsNone(items[0].source_type)

    @patch("app.api.upload.ocr_service.extract_text")
    def test_case2_cad_only(self, mock_extract):
        # Mock OCR output for CAD
        mock_extract.return_value = {
            "raw_text": "part_number: NUT-12; quantity: 4; description: CAD Hex Nut\npart_number: NUT-12; quantity: 2; description: CAD Hex Nut",
            "lines": ["part_number: NUT-12; quantity: 4; description: CAD Hex Nut", "part_number: NUT-12; quantity: 2; description: CAD Hex Nut"],
        }

        # POST upload with CAD only
        files = {
            "cad_file": ("test_cad.pdf", b"dummy_cad_content", "application/pdf"),
        }
        data = {
            "rfq_id": str(self.rfq.id),
        }
        resp = self.client.post("/api/upload/bom-cad", data=data, files=files)
        self.assertEqual(resp.status_code, 201)

        json_data = resp.json()
        self.assertEqual(len(json_data["bom_items"]), 1)
        self.assertEqual(len(json_data["cad_items"]), 2)

        # Assert duplicate merging and AI suggested row creation
        self.assertEqual(json_data["bom_items"][0]["sku_code"], "NUT-12")
        self.assertEqual(json_data["bom_items"][0]["quantity"], 6.0)
        self.assertEqual(json_data["bom_items"][0]["source_type"], "AI_CAD_SUGGESTED")

        # Check DB
        items = self.db.query(BOMItem).filter(BOMItem.rfq_id == self.rfq.id).all()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].source_type, "AI_CAD_SUGGESTED")
        self.assertEqual(items[0].quantity, 6.0)

    @patch("app.api.upload.ocr_service.extract_text")
    def test_case3_bom_and_cad(self, mock_extract):
        # We need to mock extract_text. But since extract_text is called twice (once for BOM, once for CAD),
        # we will use side_effect to return different values.
        mock_extract.side_effect = [
            # BOM call
            {
                "raw_text": "part_no: NUT-12; quantity: 2; description: Hex Nut\npart_no: NUT-12; quantity: 1; description: Hex Nut\npart_no: BOLT-5; quantity: 5; description: Bolt\npart_no: BOM-ONLY; quantity: 3; description: BOM ONLY part",
                "lines": [
                    "part_no: NUT-12; quantity: 2; description: Hex Nut",
                    "part_no: NUT-12; quantity: 1; description: Hex Nut",
                    "part_no: BOLT-5; quantity: 5; description: Bolt",
                    "part_no: BOM-ONLY; quantity: 3; description: BOM ONLY part",
                ],
            },
            # CAD call
            {
                "raw_text": "part_number: NUT-12; quantity: 4; description: CAD Hex Nut\npart_number: BOLT-5; quantity: 5; description: CAD Bolt\npart_number: CAD-ONLY; quantity: 10; description: CAD ONLY part",
                "lines": [
                    "part_number: NUT-12; quantity: 4; description: CAD Hex Nut",
                    "part_number: BOLT-5; quantity: 5; description: CAD Bolt",
                    "part_number: CAD-ONLY; quantity: 10; description: CAD ONLY part",
                ],
            },
        ]

        # POST upload with BOM and CAD
        files = {
            "bom_file": ("test_bom.pdf", b"dummy_bom_content", "application/pdf"),
            "cad_file": ("test_cad.pdf", b"dummy_cad_content", "application/pdf"),
        }
        data = {
            "rfq_id": str(self.rfq.id),
        }
        resp = self.client.post("/api/upload/bom-cad", data=data, files=files)
        self.assertEqual(resp.status_code, 201)

        json_data = resp.json()
        self.assertEqual(len(json_data["bom_items"]), 4)  # NUT-12 (reconciled), BOLT-5 (normal), BOM-ONLY (normal), CAD-ONLY (AI_ADDED)
        self.assertEqual(len(json_data["cad_items"]), 3)

        # Let's inspect each item
        bom_items_by_sku = {item["sku_code"]: item for item in json_data["bom_items"]}
        
        # 1. NUT-12 should be reconciled: BOM (2 + 1 = 3) and CAD (4). Qty mismatch -> 3 + 4 = 7
        self.assertEqual(bom_items_by_sku["NUT-12"]["quantity"], 7.0)
        self.assertEqual(bom_items_by_sku["NUT-12"]["source_type"], "RECONCILED")
        self.assertEqual(bom_items_by_sku["NUT-12"]["original_bom_qty"], 3.0)
        self.assertEqual(bom_items_by_sku["NUT-12"]["original_cad_qty"], 4.0)

        # 2. BOLT-5 should be normal (quantities are equal: BOM 5, CAD 5)
        self.assertEqual(bom_items_by_sku["BOLT-5"]["quantity"], 5.0)
        self.assertIsNone(bom_items_by_sku["BOLT-5"]["source_type"])

        # 3. BOM-ONLY should be normal
        self.assertEqual(bom_items_by_sku["BOM-ONLY"]["quantity"], 3.0)
        self.assertIsNone(bom_items_by_sku["BOM-ONLY"]["source_type"])

        # 4. CAD-ONLY should be AI_ADDED
        self.assertEqual(bom_items_by_sku["CAD-ONLY"]["quantity"], 10.0)
        self.assertEqual(bom_items_by_sku["CAD-ONLY"]["source_type"], "AI_ADDED")

        # Let's verify ai_suggestions table in DB
        suggestions = self.db.query(AISuggestion).filter(AISuggestion.rfq_id == self.rfq.id).all()
        # Should have suggestions for quantity reconciliation, part addition, and price intelligence if applicable
        recon_sug = [s for s in suggestions if s.suggestion_type == "QUANTITY_RECONCILIATION"]
        self.assertEqual(len(recon_sug), 1)
        self.assertEqual(recon_sug[0].reasoning, "Quantity reconciled from BOM 3 + CAD 4 = 7")
        self.assertEqual(recon_sug[0].status.value, "AUTO_APPLIED")

        addition_sug = [s for s in suggestions if s.suggestion_type == "PART_ADDITION"]
        self.assertEqual(len(addition_sug), 1)
        self.assertEqual(addition_sug[0].reasoning, "Part CAD-ONLY detected in CAD drawings but missing in BOM. Added to BOM items list.")
        self.assertEqual(addition_sug[0].status.value, "accepted")

    def test_fail_both_missing(self):
        # Post request with empty files or no files at all
        resp = self.client.post("/api/upload/bom-cad", data={"rfq_id": str(self.rfq.id)}, files={"bom_file": ("", b"", ""), "cad_file": ("", b"", "")})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("must be provided", resp.json()["detail"])


if __name__ == "__main__":
    unittest.main()
