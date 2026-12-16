from __future__ import annotations

# Fixture import selects this checkout before application imports.
# ruff: noqa: I001
import json
from itertools import product
from unittest.mock import patch

from tests.services_case import CardServiceCase

from minimal_kanban.models import Card
from minimal_kanban.repair_order import (
    RepairOrder,
    RepairOrderRow,
    repair_order_payment_summary_value,
)
from minimal_kanban.services.repair_order_text_renderer import render_repair_order_text


class RepairOrderListAmountsTests(CardServiceCase):
    @staticmethod
    def _card(order):
        return Card(
            id="synthetic",
            title="synthetic",
            description="",
            column="inbox",
            archived=False,
            created_at="2026-01-01T00:00:00+00:00",
            updated_at="2026-01-01T00:00:00+00:00",
            deadline_timestamp="2026-01-02T00:00:00+00:00",
            repair_order=order,
        )

    def test_list_amounts_match_order_calculations(self):
        service = self._build_service()
        payments = (
            [],
            [{"id": "cash", "amount": "1.005", "payment_method": "cash"}],
            [
                {"id": "card", "amount": "10.01", "payment_method": "card"},
                {"id": "bank", "amount": "8.335", "payment_method": "cashless"},
            ],
            [{"id": "overpaid", "amount": "1000", "payment_method": "cashless"}],
        )
        for price, order_payments in product(("0", "0.01", "13.37"), payments):
            with self.subTest(price=price, payments=order_payments):
                order = RepairOrder.from_dict(
                    {
                        "number": "1",
                        "prepayment": "1.005",
                        "works": [{"name": "synthetic", "quantity": "2.1", "price": price}],
                        "materials": [{"name": "synthetic", "quantity": "1", "price": "3.57"}],
                        "payments": order_payments,
                    }
                )
                card = self._card(order)
                item = service._serialize_repair_order_list_item(card, materialize=False)
                expected = {
                    "prepayment": order.prepayment_amount() if order.payments else order.prepayment,
                    "prepayment_display": order.prepayment_amount(),
                    "paid_total": order.prepayment_amount(),
                    "paid_total_display": order.prepayment_amount(),
                    "is_paid": order.is_paid(),
                    "payment_status": order.payment_status(),
                    "payment_status_label": order.payment_status_label(),
                    "subtotal_total": order.subtotal_amount(),
                    "taxes_total": order.taxes_amount(),
                    "works_total": order.works_total_amount(),
                    "grand_total": order.grand_total_amount(),
                    "due_total": order.due_total_amount(),
                }
                self.assertEqual({key: item[key] for key in expected}, expected)
                full = order.to_dict()
                self.assertEqual({key: full[key] for key in expected}, expected)
                self.assertEqual(full["materials_total"], order.materials_total_amount())
                self.assertEqual(full["has_prepayment"], order.has_prepayment())
                self.assertEqual(full["has_taxes"], order.has_taxes())
                self.assertEqual(full["is_empty_for_archive"], order.is_empty_for_archive())
                for redact in (False, True):
                    compact = service._serialize_repair_order_compact_item(
                        card, redact_private=redact
                    )
                    for key in (
                        "paid_total",
                        "grand_total",
                        "due_total",
                        "is_paid",
                        "payment_status",
                        "payment_status_label",
                    ):
                        self.assertEqual(compact[key], expected[key])

    def test_signed_zero_displays_do_not_override_unrounded_prepayment_flags(self):
        order = RepairOrder.from_dict(
            {
                "works": [{"total": "-0.004"}],
                "payments": [{"amount": "-0.004", "payment_method": "cashless"}],
            }
        )
        full = order.to_dict()
        self.assertEqual(full["works_total"], "-0")
        self.assertEqual(full["subtotal_total"], "0")
        self.assertEqual(full["taxes_total"], "-0")
        self.assertFalse(full["has_taxes"])
        self.assertTrue(full["has_prepayment"])
        compact = self.service._serialize_repair_order_compact_item(
            self._card(order), redact_private=True
        )
        for view in (full, compact):
            self.assertEqual(view["paid_total"], "-0")
            self.assertEqual(view["grand_total"], "0")
            self.assertEqual(view["due_total"], "0")
            self.assertTrue(view["is_paid"])
            self.assertEqual(view["payment_status"], "paid")
            self.assertEqual(view["payment_status_label"], "Оплачен")

    def test_text_renders_totals_once_and_distinguishes_noncash_total_from_due(self):
        order = RepairOrder.from_dict(
            {
                "works": [{"name": "work", "total": "80.505"}],
                "materials": [{"name": "part", "total": "4.485"}],
                "payments": [
                    {"amount": "10", "payment_method": "card"},
                    {"amount": "20", "payment_method": "cashless"},
                ],
            }
        )
        with (
            patch(
                "minimal_kanban.repair_order.repair_order_payment_summary_value",
                wraps=repair_order_payment_summary_value,
            ) as summary,
            patch.object(
                RepairOrderRow, "total_value", autospec=True, side_effect=RepairOrderRow.total_value
            ) as total,
        ):
            text = render_repair_order_text(self._card(order), json_dumps=json.dumps)
        summary.assert_called_once()
        self.assertEqual(total.call_count, 2)
        self.assertIn("Стоимость заказ-наряда за наличный расчет: 85\n", text)
        self.assertIn("Стоимость заказ-наряда по безналичному расчету: 100\n", text)
        self.assertIn("Предоплата за наличные: 10\n", text)
        self.assertIn("Предоплата по безналу: 20\n", text)
        self.assertIn("Налоги и сборы: 3\n", text)
        self.assertIn("Доплата по безналичному расчету: 68.24\n", text)
        self.assertIn("Доплата по наличному расчету: 58\n", text)

    def test_one_fresh_summary_and_one_pass_over_each_section_per_view(self):
        service = self._build_service()
        card = self._card(RepairOrder(number="1"))
        order = card.repair_order
        for view in (
            order.to_dict,
            lambda: service._serialize_repair_order_compact_item(card, redact_private=False),
            lambda: service._serialize_repair_order_list_item(card, materialize=False),
        ):
            order.works.clear()
            order.materials.clear()
            with (
                patch(
                    "minimal_kanban.repair_order.repair_order_payment_summary_value",
                    wraps=repair_order_payment_summary_value,
                ) as summary,
                patch.object(
                    RepairOrderRow,
                    "total_value",
                    autospec=True,
                    side_effect=RepairOrderRow.total_value,
                ) as total,
            ):
                self.assertEqual(view()["due_total"], "0")
                summary.assert_called_once()
                order.works.append(RepairOrderRow(total="0.005"))
                order.materials.append(RepairOrderRow(total="0.005"))
                self.assertEqual(view()["due_total"], "0.02")
                self.assertEqual(summary.call_count, 2)
                self.assertEqual(total.call_count, 2)
                order.materials[0].total = "5"
                self.assertEqual(view()["due_total"], "5.01")
                self.assertEqual(summary.call_count, 3)
                self.assertEqual(total.call_count, 4)
