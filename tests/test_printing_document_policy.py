"""The selected print form determines which fields are required."""

from __future__ import annotations

import unittest

from tests.source_path_support import ensure_source_path

ensure_source_path()

from minimal_kanban.models import Card
from minimal_kanban.printing.document_policy import missing_document_fields
from minimal_kanban.printing.models import SUPPORTED_PRINT_DOCUMENT_TYPES, InspectionSheetFormData
from minimal_kanban.repair_order import RepairOrder


class PrintFieldPolicyTests(unittest.TestCase):
    def setUp(self):
        self.card = Card.from_dict({"id": "SYNTHETIC", "title": "SYNTHETIC"})
        self.order = RepairOrder()
        self.sheet = InspectionSheetFormData()

    def missing(self, kind, *, works=False, materials=False):
        return missing_document_fields(
            kind,
            card=self.card,
            order=self.order,
            inspection_form=self.sheet,
            has_works=works,
            has_materials=materials,
        )

    def test_missing_fields_keep_their_display_order_for_every_document(self):
        customer = ["client", "phone"]
        vehicle = ["vehicle", "vin"]
        full = customer + vehicle + ["works", "materials"]
        expected = {
            "repair_order": full,
            "technical_repair_order": vehicle,
            "vehicle_acceptance_act": customer + vehicle,
            "invoice": full,
            "invoice_factura": ["client", "line_items"],
            "upd": ["client", "line_items"],
            "inspection_sheet": [
                "client",
                "vehicle",
                "complaint_summary",
                "findings",
                "recommendations",
            ],
            "completion_act": full,
            "parts_sale": customer + ["materials"],
        }
        self.assertEqual(set(expected), set(SUPPORTED_PRINT_DOCUMENT_TYPES))
        for kind, fields in expected.items():
            with self.subTest(document=kind):
                self.assertEqual(self.missing(kind), fields)

    def test_inspection_sheet_uses_its_own_fields_and_ignores_empty_spaces(self):
        self.card.vehicle = "SYNTHETIC VEHICLE"
        self.order.client = "SYNTHETIC CLIENT"
        self.sheet.findings = "SYNTHETIC FINDING"
        self.sheet.recommendations = "  \n  "
        self.assertEqual(
            self.missing("inspection_sheet"),
            ["client", "vehicle", "complaint_summary", "recommendations"],
        )
        self.assertEqual(self.missing("technical_repair_order"), ["vin"])

    def test_regulated_documents_allow_either_line_type(self):
        self.order.client = "SYNTHETIC CLIENT"
        for kind in ("invoice_factura", "upd"):
            with self.subTest(document=kind):
                self.assertEqual(self.missing(kind, works=True), [])
                self.assertEqual(self.missing(kind, materials=True), [])
        self.assertEqual(self.missing("parts_sale", works=True), ["phone", "materials"])
