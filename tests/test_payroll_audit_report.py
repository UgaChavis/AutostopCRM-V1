from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path
from types import ModuleType
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "payroll_audit_report.py"


def load_payroll_audit_report_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("payroll_audit_report", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise AssertionError("payroll_audit_report.py is importable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class FakeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        _ = (exc_type, exc, tb)

    def read(self, size: int = -1) -> bytes:
        body = json.dumps(self._payload, ensure_ascii=False).encode("utf-8")
        if size is None or size < 0:
            return body
        return body[:size]


class RawResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self) -> RawResponse:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        _ = (exc_type, exc, tb)

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            return self._body
        return self._body[:size]


def _ok(data: dict[str, object]) -> dict[str, object]:
    return {"ok": True, "data": data}


class PayrollAuditReportTests(unittest.TestCase):
    @patch.dict("os.environ", {"AUTOSTOPCRM_BUSINESS_TIMEZONE": "Asia/Krasnoyarsk"})
    def test_audit_uses_service_month_across_the_year_boundary(self) -> None:
        module = load_payroll_audit_report_module()
        instant = datetime.fromisoformat("2026-12-31T17:00:00+00:00")
        expected = ["2027-01", "2026-12"]
        with patch.object(module, "datetime") as clock:
            clock.now.side_effect = lambda tz=None: (
                instant.astimezone(tz) if tz else instant.replace(tzinfo=None)
            )
            self.assertEqual(module._month_keys(2), expected)
        self.assertEqual(module._month_keys(2, reference=instant), expected)
        self.assertEqual(
            module._month_keys(2, reference=datetime(2026, 12, 31)), ["2026-12", "2026-11"]
        )

    def test_build_payroll_audit_accepts_balanced_report_and_ledger(self) -> None:
        module = load_payroll_audit_report_module()
        employee = {"id": "emp-1", "name": "Иван Мастер"}
        responses = {
            "/api/list_employees": _ok({"employees": [employee]}),
            "/api/get_payroll_report": _ok(
                {
                    "summary": [
                        {
                            "employee_id": "emp-1",
                            "employee_name": "Иван Мастер",
                            "base_salary_accrued_total": "1000",
                            "shift_accrued_total": "500",
                            "work_accrued_total": "2000",
                            "materials_accrued_total": "300",
                            "accrued_total": "3800",
                        }
                    ],
                    "detail_rows": [
                        {
                            "row_type": "base_salary",
                            "employee_id": "emp-1",
                            "salary_amount": "1000",
                        },
                        {
                            "row_type": "shift_accrual",
                            "employee_id": "emp-1",
                            "salary_amount": "500",
                        },
                        {"row_type": "work", "employee_id": "emp-1", "salary_amount": "2000"},
                        {
                            "row_type": "material",
                            "employee_id": "emp-1",
                            "material_profit": "3000",
                            "material_percent": "10",
                            "salary_amount": "300",
                        },
                    ],
                }
            ),
            "/api/get_employee_salary_ledger": _ok(
                {
                    "employee_id": "emp-1",
                    "employee_name": "Иван Мастер",
                    "accrued_total": "3800",
                    "payout_total": "1000",
                    "advance_total": "500",
                    "balance_total": "2300",
                    "journal_total": 1,
                    "journal_rows": [
                        {
                            "kind": "work_accrual",
                            "employee_id": "emp-1",
                            "card_id": "card-1",
                            "repair_order_number": "42",
                            "amount": "2000",
                        }
                    ],
                }
            ),
        }

        def fake_urlopen(request, timeout):
            _ = timeout
            path = urlparse(request.full_url).path
            return FakeResponse(responses[path])

        result = module.build_payroll_audit(
            "https://crm.autostopcrm.ru",
            months_back=1,
            ledger_months=6,
            urlopen=fake_urlopen,
            reference=datetime(2026, 5, 29),
        )

        self.assertEqual(result["summary"]["issues_total"], 0)
        self.assertEqual(result["summary"]["employees_total"], 1)

    def test_ledger_applies_the_signed_balance_reset_once(self) -> None:
        audit = load_payroll_audit_report_module()
        for reset, expected in (("-70.25", "0"), ("3.5", "73.75")):
            with self.subTest(reset=reset):
                ledger = {
                    "accrued_total": "100.25",
                    "advance_total": "10",
                    "payout_total": "20",
                    "balance_reset_total": reset,
                    "balance_total": expected,
                    "journal_total": 0,
                    "journal_rows": [],
                }
                self.assertEqual(audit._audit_ledger(ledger, {"id": "e1"}), [])
                ledger["balance_total"] = "70.25"
                (issue,) = audit._audit_ledger(ledger, {"id": "e1"})
                self.assertEqual(issue["code"], "payroll_ledger_balance_mismatch")
                self.assertEqual(issue["data"]["expected_balance"], expected)
                self.assertEqual(issue["data"]["balance_reset_total"], reset)

    def test_signed_line_reversals_count_in_their_employee_components(self) -> None:
        audit = load_payroll_audit_report_module()
        report = {
            "summary": [
                {
                    "employee_id": "e1",
                    "work_accrued_total": "20",
                    "materials_accrued_total": "3",
                    "accrued_total": "23",
                },
                {"employee_id": "e2", "work_accrued_total": "-5", "accrued_total": "-5"},
            ],
            "detail_rows": [
                {"employee_id": "e1", "row_type": "work", "salary_amount": "40"},
                {"employee_id": "e1", "row_type": "work_reversal", "salary_amount": "-20"},
                {
                    "employee_id": "e1",
                    "row_type": "material",
                    "salary_amount": "8",
                    "material_profit": "80",
                    "material_percent": "10",
                },
                {
                    "employee_id": "e1",
                    "row_type": "material_reversal",
                    "salary_amount": "-5",
                    "material_profit": "-50",
                    "material_percent": "10",
                },
                {"employee_id": "e2", "row_type": "work_reversal", "salary_amount": "-5"},
            ],
        }
        self.assertEqual(audit._audit_report_totals(report, month="2026-12"), [])
        report["detail_rows"][3]["material_profit"] = "-40"
        report["summary"][1].update(work_accrued_total="0", materials_accrued_total="-5")
        issues = audit._audit_report_totals(report, month="2026-12")
        self.assertCountEqual(
            [(i["employee_id"], i["code"]) for i in issues],
            [
                ("e1", "payroll_material_salary_formula_mismatch"),
                ("e2", "payroll_detail_total_mismatch"),
            ],
        )

    def test_audit_ledger_reports_invalid_journal_total_without_crashing(self) -> None:
        module = load_payroll_audit_report_module()

        issues = module._audit_ledger(
            {
                "employee_id": "emp-1",
                "employee_name": "Иван Мастер",
                "accrued_total": "0",
                "payout_total": "0",
                "advance_total": "0",
                "balance_total": "0",
                "journal_total": 1e308,
                "journal_rows": [],
            },
            {"id": "emp-1", "name": "Иван Мастер"},
        )

        self.assertEqual(
            [item["code"] for item in issues], ["payroll_ledger_journal_count_mismatch"]
        )

    def test_detects_repeated_ledger_entries_without_a_row_employee(self) -> None:
        audit = load_payroll_audit_report_module()
        for kind, field in (
            ("accrual", "accrual_id"),
            ("payout", "transaction_id"),
            ("salary_balance_reset", "balance_reset_id"),
        ):
            with self.subTest(kind=kind):
                row = {
                    "kind": kind,
                    "created_at": "18.12.2026 10:00",
                    "amount_minor": 150,
                    field: "first",
                }
                rows = [row, {**row, field: "second"}, {**row, "amount_minor": 151}]
                legacy_line = {"kind": "accrual", "amount_minor": 150, "work_name": "Same"}
                rows.extend([legacy_line, dict(legacy_line)])
                ledger = {"employee_id": "e1", "journal_rows": rows, "journal_total": len(rows)}
                self.assertEqual(audit._audit_ledger(ledger, {}), [])
                rows.append(dict(row))
                ledger["journal_total"] = len(rows)
                (issue,) = audit._audit_ledger(ledger, {})
                self.assertEqual(issue["code"], "payroll_duplicate_ledger_row")
                self.assertEqual(issue["employee_id"], "e1")
                self.assertEqual(issue["data"]["duplicate_count"], 2)

    def test_build_payroll_audit_default_urlopen_does_not_follow_redirects(self) -> None:
        module = load_payroll_audit_report_module()
        responses = {
            "/api/list_employees": _ok({"employees": []}),
            "/api/get_payroll_report": _ok({"summary": [], "detail_rows": []}),
        }
        seen_paths: list[str] = []

        def safe_urlopen(request, timeout):
            _ = timeout
            path = urlparse(request.full_url).path
            seen_paths.append(path)
            return FakeResponse(responses[path])

        with (
            patch.object(module, "_urlopen_no_redirect", side_effect=safe_urlopen) as opener,
            patch.object(module.urllib.request, "urlopen") as urlopen,
        ):
            result = module.build_payroll_audit(
                "https://crm.autostopcrm.ru",
                months_back=1,
                ledger_months=1,
                reference=datetime(2026, 5, 29),
            )

        self.assertEqual(result["summary"]["issues_total"], 0)
        self.assertEqual(seen_paths, ["/api/list_employees", "/api/get_payroll_report"])
        self.assertEqual(opener.call_count, 2)
        urlopen.assert_not_called()

    def test_fetch_json_rejects_nonstandard_json_constants(self) -> None:
        module = load_payroll_audit_report_module()

        def fake_urlopen(request, timeout):
            _ = (request, timeout)
            return FakeResponse({"ok": True, "data": {"employees": [{"score": float("nan")}]}})

        with self.assertRaisesRegex(ValueError, "Unsupported JSON constant: NaN"):
            module._fetch_json(
                "https://crm.autostopcrm.ru",
                "/api/list_employees",
                timeout=5,
                urlopen=fake_urlopen,
            )

    def test_fetch_json_rejects_deeply_nested_response(self) -> None:
        module = load_payroll_audit_report_module()
        deep_json = ("[" * 5000 + "0" + "]" * 5000).encode("utf-8")

        def fake_urlopen(request, timeout):
            _ = (request, timeout)
            return RawResponse(deep_json)

        with self.assertRaisesRegex(
            ValueError,
            "payroll audit response JSON is too deeply nested",
        ):
            module._fetch_json(
                "https://crm.autostopcrm.ru",
                "/api/list_employees",
                timeout=5,
                urlopen=fake_urlopen,
            )

    def test_fetch_json_rejects_oversized_response(self) -> None:
        module = load_payroll_audit_report_module()

        class HugeResponse:
            def __enter__(self) -> HugeResponse:
                return self

            def __exit__(self, exc_type, exc, tb) -> None:
                _ = (exc_type, exc, tb)

            def read(self, size: int = -1) -> bytes:
                return b"x" * max(0, size)

        def fake_urlopen(request, timeout):
            _ = (request, timeout)
            return HugeResponse()

        with patch.object(module, "AUDIT_RESPONSE_MAX_BYTES", 4):
            with self.assertRaisesRegex(ValueError, "payroll audit response is too large"):
                module._fetch_json(
                    "https://crm.autostopcrm.ru",
                    "/api/list_employees",
                    timeout=5,
                    urlopen=fake_urlopen,
                )

    def test_fetch_json_rejects_redirect_response(self) -> None:
        module = load_payroll_audit_report_module()

        def fake_urlopen(request, timeout):
            _ = (request, timeout)
            raise module.urllib.error.HTTPError(
                url="https://crm.autostopcrm.ru/api/list_employees",
                code=302,
                msg="Found",
                hdrs={"Location": "https://example.test/api/list_employees"},
                fp=None,
            )

        with self.assertRaisesRegex(ValueError, "payroll audit response redirected"):
            module._fetch_json(
                "https://crm.autostopcrm.ru",
                "/api/list_employees",
                timeout=5,
                urlopen=fake_urlopen,
            )

    def test_json_dumps_sanitizes_nonfinite_values(self) -> None:
        module = load_payroll_audit_report_module()

        encoded = module._json_dumps({"ok": True, "value": float("nan"), "ratio": 1.25})

        self.assertNotIn("NaN", encoded)
        self.assertEqual(json.loads(encoded), {"ok": True, "value": None, "ratio": 1.25})

    def test_json_dumps_handles_self_referential_payload(self) -> None:
        module = load_payroll_audit_report_module()
        payload: dict[str, object] = {"ok": True}
        payload["self"] = payload

        encoded = module._json_dumps(payload)
        decoded = json.loads(encoded)
        node = decoded
        for _ in range(8):
            node = node["self"]

        self.assertIsInstance(node, str)

    def test_build_payroll_audit_reports_mismatches_and_duplicates(self) -> None:
        module = load_payroll_audit_report_module()
        employee = {"id": "emp-1", "name": "Иван Мастер"}
        duplicate_detail = {
            "row_type": "work",
            "employee_id": "emp-1",
            "card_id": "",
            "repair_order_number": "42",
            "closed_at": "29.05.2026 12:00",
            "vehicle": "Toyota",
            "salary_amount": "1000",
        }
        duplicate_ledger = {
            "kind": "work_accrual",
            "employee_id": "emp-1",
            "card_id": "card-1",
            "repair_order_number": "42",
            "closed_at": "29.05.2026 12:00",
            "work_name": "Диагностика",
            "amount": "1000",
        }
        seen_queries: list[dict[str, list[str]]] = []
        responses = {
            "/api/list_employees": _ok({"employees": [employee]}),
            "/api/get_payroll_report": _ok(
                {
                    "summary": [
                        {
                            "employee_id": "emp-1",
                            "employee_name": "Иван Мастер",
                            "base_salary_accrued_total": "0",
                            "shift_accrued_total": "0",
                            "work_accrued_total": "1500",
                            "materials_accrued_total": "0",
                            "accrued_total": "1200",
                        }
                    ],
                    "detail_rows": [duplicate_detail, dict(duplicate_detail)],
                }
            ),
            "/api/get_employee_salary_ledger": _ok(
                {
                    "employee_id": "emp-1",
                    "employee_name": "Иван Мастер",
                    "accrued_total": "1200",
                    "payout_total": "100",
                    "advance_total": "100",
                    "balance_total": "900",
                    "journal_total": 2,
                    "journal_rows": [duplicate_ledger, dict(duplicate_ledger)],
                }
            ),
        }

        def fake_urlopen(request, timeout):
            _ = timeout
            parsed = urlparse(request.full_url)
            seen_queries.append(parse_qs(parsed.query))
            return FakeResponse(responses[parsed.path])

        result = module.build_payroll_audit(
            "https://crm.autostopcrm.ru",
            months_back=1,
            ledger_months=3,
            urlopen=fake_urlopen,
            reference=datetime(2026, 5, 29),
        )
        codes = {issue["code"] for issue in result["issues"]}

        self.assertIn("payroll_summary_total_mismatch", codes)
        self.assertIn("payroll_detail_total_mismatch", codes)
        self.assertIn("payroll_duplicate_detail_row", codes)
        self.assertIn("payroll_ledger_balance_mismatch", codes)
        self.assertIn("payroll_duplicate_ledger_row", codes)
        self.assertIn({"month": ["2026-05"]}, seen_queries)
        self.assertIn({"employee_id": ["emp-1"], "months": ["3"]}, seen_queries)

    def test_build_payroll_audit_reports_material_formula_mismatch(self) -> None:
        module = load_payroll_audit_report_module()
        employee = {"id": "emp-1", "name": "Иван Снабженец"}
        responses = {
            "/api/list_employees": _ok({"employees": [employee]}),
            "/api/get_payroll_report": _ok(
                {
                    "summary": [
                        {
                            "employee_id": "emp-1",
                            "employee_name": "Иван Снабженец",
                            "base_salary_accrued_total": "0",
                            "shift_accrued_total": "0",
                            "work_accrued_total": "0",
                            "materials_accrued_total": "500",
                            "accrued_total": "500",
                        }
                    ],
                    "detail_rows": [
                        {
                            "row_type": "material",
                            "employee_id": "emp-1",
                            "employee_name": "Иван Снабженец",
                            "card_id": "card-1",
                            "repair_order_number": "52",
                            "material_name": "Фильтр",
                            "material_profit": "1000",
                            "material_percent": "10",
                            "salary_amount": "500",
                        }
                    ],
                }
            ),
            "/api/get_employee_salary_ledger": _ok(
                {
                    "employee_id": "emp-1",
                    "employee_name": "Иван Снабженец",
                    "accrued_total": "500",
                    "payout_total": "0",
                    "advance_total": "0",
                    "balance_total": "500",
                    "journal_total": 0,
                    "journal_rows": [],
                }
            ),
        }

        def fake_urlopen(request, timeout):
            _ = timeout
            return FakeResponse(responses[urlparse(request.full_url).path])

        result = module.build_payroll_audit(
            "https://crm.autostopcrm.ru",
            months_back=1,
            ledger_months=6,
            urlopen=fake_urlopen,
            reference=datetime(2026, 5, 29),
        )

        issue = next(
            item
            for item in result["issues"]
            if item["code"] == "payroll_material_salary_formula_mismatch"
        )
        self.assertEqual(issue["data"]["expected_salary_amount"], "100")
        self.assertEqual(issue["data"]["salary_amount"], "500")

    def test_only_one_matching_reversal_cancels_the_order_base_check(self) -> None:
        audit = load_payroll_audit_report_module()
        accrual = {
            "row_type": "repair_order_accrual",
            "accrual_id": "original",
            "employee_id": "e1",
            "card_id": "c1",
            "base_amount": "1000",
            "repair_order_percent": "5",
            "salary_amount": "50",
        }
        reversal = {
            **accrual,
            "row_type": "repair_order_accrual_reversal",
            "accrual_id": "undo",
            "related_accrual_id": "original",
            "salary_amount": "-50.00",
        }

        def codes(rows):
            return [
                issue["code"]
                for issue in audit._audit_repair_order_cash_base_issues(
                    {"detail_rows": rows},
                    cards_by_id={
                        "c1": {
                            "repair_order": {
                                "subtotal_total": "1200",
                                "status": "closed",
                                "is_paid": True,
                            }
                        }
                    },
                    month="2026-12",
                )
            ]

        self.assertEqual(codes([reversal, accrual]), [])
        self.assertEqual(codes([reversal]), [])  # The original can belong to last month.
        base_mismatch = "payroll_repair_order_cash_base_mismatch"
        self.assertEqual(codes([accrual]), [base_mismatch])
        for changes in (
            {"employee_id": "e2"},
            {"card_id": "c2"},
            {"base_amount": "500", "repair_order_percent": "10"},
            {"salary_amount": "-30"},
            {"salary_amount": "50"},
            {},
        ):
            with self.subTest(changes=changes):
                rows = [accrual, {**reversal, **changes}]
                if not changes:
                    rows.append({**reversal, "accrual_id": "repeat"})
                self.assertCountEqual(
                    codes(rows), ["payroll_repair_order_reversal_mismatch", base_mismatch]
                )

        # Old periods still report a broken pair, never a later change to the live order.
        history_issues = audit._audit_work_card_formulas(
            {"detail_rows": [accrual, {**reversal, "employee_id": "e2"}]},
            reported_totals={},
            month="2026-11",
            cards_by_id={"c1": {"repair_order": {"subtotal_total": "1200"}}},
            audit_current_order_accruals=False,
        )
        self.assertEqual(
            [issue["code"] for issue in history_issues], ["payroll_repair_order_reversal_mismatch"]
        )

    def test_build_payroll_audit_compares_order_accrual_with_cash_price(self) -> None:
        module = load_payroll_audit_report_module()
        employee = {"id": "emp-1", "name": "Сергей Мастер"}
        responses = {
            "/api/list_employees": _ok({"employees": [employee]}),
            "/api/get_payroll_report": _ok(
                {
                    "summary": [
                        {
                            "employee_id": "emp-1",
                            "employee_name": "Сергей Мастер",
                            "base_salary_accrued_total": "0",
                            "shift_accrued_total": "0",
                            "work_accrued_total": "0",
                            "materials_accrued_total": "0",
                            "repair_order_accrued_total": "60",
                            "accrued_total": "60",
                        }
                    ],
                    "detail_rows": [
                        {
                            "row_type": "repair_order_accrual",
                            "employee_id": "emp-1",
                            "employee_name": "Сергей Мастер",
                            "card_id": "card-1",
                            "repair_order_number": "75",
                            "base_amount": "1500",
                            "repair_order_percent": "4",
                            "salary_amount": "60",
                            "accrual_id": "accrual-1",
                        }
                    ],
                }
            ),
            "/api/get_cards": _ok(
                {
                    "cards": [
                        {
                            "id": "card-1",
                            "repair_order": {
                                "number": "75",
                                "status": "closed",
                                "is_paid": True,
                                "subtotal_total": "2000",
                                "works": [],
                            },
                        }
                    ]
                }
            ),
            "/api/get_employee_salary_ledger": _ok(
                {
                    "employee_id": "emp-1",
                    "employee_name": "Сергей Мастер",
                    "accrued_total": "60",
                    "payout_total": "0",
                    "advance_total": "0",
                    "balance_total": "60",
                    "journal_total": 1,
                    "journal_rows": [
                        {
                            "kind": "repair_order_accrual",
                            "employee_id": "emp-1",
                            "card_id": "card-1",
                            "repair_order_number": "75",
                            "amount": "60",
                        }
                    ],
                }
            ),
        }

        def fake_urlopen(request, timeout):
            _ = timeout
            return FakeResponse(responses[urlparse(request.full_url).path])

        result = module.build_payroll_audit(
            "https://crm.autostopcrm.ru",
            months_back=1,
            ledger_months=6,
            urlopen=fake_urlopen,
            reference=datetime(2026, 5, 29),
        )

        issue = next(
            item
            for item in result["issues"]
            if item["code"] == "payroll_repair_order_cash_base_mismatch"
        )
        self.assertEqual(issue["data"]["recorded_base"], "1500")
        self.assertEqual(issue["data"]["cash_price_subtotal_total"], "2000")

    def test_build_payroll_audit_reports_accrual_for_missing_employee(self) -> None:
        module = load_payroll_audit_report_module()
        responses = {
            "/api/list_employees": _ok({"employees": []}),
            "/api/get_payroll_report": _ok(
                {
                    "summary": [
                        {
                            "employee_id": "deleted-employee",
                            "employee_name": "Удаленный мастер",
                            "base_salary_accrued_total": "0",
                            "shift_accrued_total": "0",
                            "work_accrued_total": "1500",
                            "materials_accrued_total": "0",
                            "accrued_total": "1500",
                        }
                    ],
                    "detail_rows": [
                        {
                            "row_type": "work",
                            "employee_id": "deleted-employee",
                            "employee_name": "Удаленный мастер",
                            "card_id": "card-1",
                            "repair_order_number": "72",
                            "salary_amount": "1500",
                        }
                    ],
                }
            ),
            "/api/get_cards": _ok({"cards": []}),
            "/api/get_card": _ok({"card": {}}),
        }

        def fake_urlopen(request, timeout):
            _ = timeout
            return FakeResponse(responses[urlparse(request.full_url).path])

        result = module.build_payroll_audit(
            "https://crm.autostopcrm.ru",
            months_back=1,
            ledger_months=6,
            urlopen=fake_urlopen,
            reference=datetime(2026, 5, 29),
        )

        issue = next(
            item for item in result["issues"] if item["code"] == "payroll_accrual_missing_employee"
        )
        self.assertEqual(issue["severity"], "error")
        self.assertEqual(issue["employee_id"], "deleted-employee")
        self.assertEqual(issue["employee_name"], "Удаленный мастер")
        self.assertEqual(issue["data"]["detail_rows"], 1)
        self.assertEqual(issue["data"]["row_types"], ["summary", "work"])

    def test_build_payroll_audit_reports_work_formula_mismatch_from_card(self) -> None:
        module = load_payroll_audit_report_module()
        employee = {"id": "emp-1", "name": "Иван Мастер"}
        seen_queries: list[dict[str, list[str]]] = []
        responses = {
            "/api/list_employees": _ok({"employees": [employee]}),
            "/api/get_payroll_report": _ok(
                {
                    "summary": [
                        {
                            "employee_id": "emp-1",
                            "employee_name": "Иван Мастер",
                            "base_salary_accrued_total": "0",
                            "shift_accrued_total": "0",
                            "work_accrued_total": "2000",
                            "materials_accrued_total": "0",
                            "accrued_total": "2000",
                        }
                    ],
                    "detail_rows": [
                        {
                            "row_type": "work",
                            "employee_id": "emp-1",
                            "employee_name": "Иван Мастер",
                            "card_id": "card-1",
                            "repair_order_number": "72",
                            "closed_at": "29.05.2026 12:00",
                            "vehicle": "Toyota",
                            "salary_amount": "2000",
                        }
                    ],
                }
            ),
            "/api/get_cards": _ok(
                {
                    "cards": [
                        {
                            "id": "card-1",
                            "repair_order": {
                                "number": "72",
                                "works": [
                                    {
                                        "name": "Диагностика",
                                        "quantity": "1",
                                        "price": "10000",
                                        "executor_id": "emp-1",
                                        "work_executor_id_snapshot": "emp-1",
                                        "work_executor_name_snapshot": "Иван Мастер",
                                        "salary_mode_snapshot": "percent_only",
                                        "work_percent_snapshot": "20",
                                        "work_salary_cost_price": "1000",
                                        "salary_amount": "2000",
                                        "salary_accrued_at": "29.05.2026 12:00",
                                    }
                                ],
                            },
                        }
                    ]
                }
            ),
            "/api/get_employee_salary_ledger": _ok(
                {
                    "employee_id": "emp-1",
                    "employee_name": "Иван Мастер",
                    "accrued_total": "2000",
                    "payout_total": "0",
                    "advance_total": "0",
                    "balance_total": "2000",
                    "journal_total": 0,
                    "journal_rows": [],
                }
            ),
        }

        def fake_urlopen(request, timeout):
            _ = timeout
            parsed = urlparse(request.full_url)
            seen_queries.append(parse_qs(parsed.query))
            return FakeResponse(responses[parsed.path])

        result = module.build_payroll_audit(
            "https://crm.autostopcrm.ru",
            months_back=1,
            ledger_months=6,
            urlopen=fake_urlopen,
            reference=datetime(2026, 5, 29),
        )

        issue = next(
            item
            for item in result["issues"]
            if item["code"] == "payroll_work_salary_formula_mismatch"
        )
        self.assertEqual(issue["data"]["expected_salary_amount"], "1800")
        self.assertEqual(issue["data"]["salary_amount"], "2000")
        self.assertIn({"include_archived": ["true"]}, seen_queries)

    def test_corrected_work_is_checked_against_snapshots_in_each_accrual_month(self) -> None:
        audit = load_payroll_audit_report_module()
        employee = {"id": "e1"}

        def cycle(i, closed_at, amount):
            return {
                "id": str(i),
                "card_id": "c1",
                "closed_at": closed_at,
                "snapshot": {
                    "works": [
                        {
                            "executor_id": "e1",
                            "salary_amount": amount,
                            "salary_accrued_at": closed_at,
                        }
                    ]
                },
            }

        cycles = [
            cycle(1, "20.04.2026 12:30", "100"),
            cycle(2, "02.05.2026 09:00", "130"),
            cycle(3, "03.05.2026 09:00", "150"),
        ]
        # After the latest correction the live row only contains the final accrual.
        current = {"works": cycles[-1]["snapshot"]["works"], "cycle_count": 3}
        calls = []

        def fetch(request, timeout):
            url = urlparse(request.full_url)
            query = parse_qs(url.query)
            self.assertEqual(request.get_method(), "GET")
            if url.path == "/api/get_payroll_report":
                positive, negative = (
                    ("280", "-230") if query["month"] == ["2026-05"] else ("100", "0")
                )
                net = str(int(positive) + int(negative))
                rows = [
                    {
                        "row_type": "work",
                        "employee_id": "e1",
                        "card_id": "c1",
                        "salary_amount": positive,
                    }
                ]
                if negative != "0":
                    rows.append(
                        {
                            "row_type": "work_reversal",
                            "employee_id": "e1",
                            "card_id": "c1",
                            "salary_amount": negative,
                        }
                    )
                return FakeResponse(
                    _ok(
                        {
                            "summary": [
                                {
                                    "employee_id": "e1",
                                    "work_accrued_total": net,
                                    "accrued_total": net,
                                }
                            ],
                            "detail_rows": rows,
                        }
                    )
                )
            if url.path == "/api/get_repair_order_cycles":
                self.assertEqual(query, {"card_id": ["c1"]})
                calls.append(url.path)
                return FakeResponse(_ok({"card_id": "c1", "cycles": cycles}))
            return FakeResponse(
                _ok(
                    {
                        "/api/list_employees": {"employees": [employee]},
                        "/api/get_cards": {"cards": [{"id": "c1", "repair_order": current}]},
                        "/api/get_employee_salary_ledger": {
                            "employee_id": "e1",
                            "journal_total": 0,
                        },
                    }[url.path]
                )
            )

        def audit_months():
            return audit.build_payroll_audit(
                "https://synthetic.invalid",
                months_back=2,
                reference=datetime(2026, 5, 10),
                urlopen=fetch,
            )["issues"]

        self.assertEqual(audit_months(), [])
        self.assertEqual(len(calls), 1)
        cycles[0]["snapshot"]["works"][0]["salary_amount"] = "99"
        (issue,) = audit_months()
        self.assertEqual(
            (issue["code"], issue["month"]), ("payroll_work_report_card_total_mismatch", "2026-04")
        )
        for broken in (
            None,
            cycles[0],
            {**cycles[-1], "card_id": "other"},
            {**cycles[-1], "closed_at": "bad"},
            {**cycles[-1], "snapshot": {"works": [None]}},
        ):
            with self.subTest(invalid=broken), self.assertRaisesRegex(ValueError, "history"):
                cycles[-1] = broken
                audit_months()
        cycles.pop()
        with self.assertRaisesRegex(ValueError, "history"):
            audit_months()

    def test_build_payroll_audit_accepts_work_override_with_cost_price(self) -> None:
        module = load_payroll_audit_report_module()
        employee = {"id": "emp-1", "name": "Иван Мастер"}
        responses = {
            "/api/list_employees": _ok({"employees": [employee]}),
            "/api/get_payroll_report": _ok(
                {
                    "summary": [
                        {
                            "employee_id": "emp-1",
                            "employee_name": "Иван Мастер",
                            "base_salary_accrued_total": "0",
                            "shift_accrued_total": "0",
                            "work_accrued_total": "10400",
                            "materials_accrued_total": "0",
                            "accrued_total": "10400",
                        }
                    ],
                    "detail_rows": [
                        {
                            "row_type": "work",
                            "employee_id": "emp-1",
                            "employee_name": "Иван Мастер",
                            "card_id": "card-1",
                            "repair_order_number": "73",
                            "closed_at": "29.05.2026 12:00",
                            "vehicle": "Toyota",
                            "salary_amount": "10400",
                        }
                    ],
                }
            ),
            "/api/get_cards": _ok(
                {
                    "cards": [
                        {
                            "id": "card-1",
                            "repair_order": {
                                "number": "73",
                                "works": [
                                    {
                                        "name": "Работа с подрядом",
                                        "quantity": "1",
                                        "price": "20000",
                                        "executor_id": "emp-1",
                                        "work_executor_id_snapshot": "emp-1",
                                        "work_executor_name_snapshot": "Иван Мастер",
                                        "salary_mode_snapshot": "percent_only",
                                        "work_percent_snapshot": "45",
                                        "work_salary_override_enabled": "true",
                                        "work_salary_guarantee": "5000",
                                        "work_salary_percent_override": "45",
                                        "work_salary_cost_price": "3000",
                                        "salary_amount": "10400",
                                        "salary_accrued_at": "29.05.2026 12:00",
                                    }
                                ],
                            },
                        }
                    ]
                }
            ),
            "/api/get_employee_salary_ledger": _ok(
                {
                    "employee_id": "emp-1",
                    "employee_name": "Иван Мастер",
                    "accrued_total": "10400",
                    "payout_total": "0",
                    "advance_total": "0",
                    "balance_total": "10400",
                    "journal_total": 0,
                    "journal_rows": [],
                }
            ),
        }

        def fake_urlopen(request, timeout):
            _ = timeout
            return FakeResponse(responses[urlparse(request.full_url).path])

        result = module.build_payroll_audit(
            "https://crm.autostopcrm.ru",
            months_back=1,
            ledger_months=6,
            urlopen=fake_urlopen,
            reference=datetime(2026, 5, 29),
        )

        self.assertNotIn(
            "payroll_work_salary_formula_mismatch",
            {item["code"] for item in result["issues"]},
        )

    def test_build_payroll_audit_uses_work_sale_snapshot_after_closed_edit(self) -> None:
        module = load_payroll_audit_report_module()
        employee = {"id": "emp-1", "name": "Иван Мастер"}
        responses = {
            "/api/list_employees": _ok({"employees": [employee]}),
            "/api/get_payroll_report": _ok(
                {
                    "summary": [
                        {
                            "employee_id": "emp-1",
                            "employee_name": "Иван Мастер",
                            "base_salary_accrued_total": "0",
                            "shift_accrued_total": "0",
                            "work_accrued_total": "100",
                            "materials_accrued_total": "0",
                            "accrued_total": "100",
                        }
                    ],
                    "detail_rows": [
                        {
                            "row_type": "work",
                            "employee_id": "emp-1",
                            "employee_name": "Иван Мастер",
                            "card_id": "card-1",
                            "repair_order_number": "74",
                            "closed_at": "29.05.2026 12:00",
                            "vehicle": "Toyota",
                            "salary_amount": "100",
                        }
                    ],
                }
            ),
            "/api/get_cards": _ok(
                {
                    "cards": [
                        {
                            "id": "card-1",
                            "repair_order": {
                                "number": "74",
                                "works": [
                                    {
                                        "name": "Диагностика",
                                        "quantity": "5",
                                        "price": "1000",
                                        "executor_id": "emp-1",
                                        "work_executor_id_snapshot": "emp-1",
                                        "work_executor_name_snapshot": "Иван Мастер",
                                        "work_quantity_snapshot": "1",
                                        "work_price_snapshot": "1000",
                                        "work_total_snapshot": "1000",
                                        "salary_mode_snapshot": "percent_only",
                                        "work_percent_snapshot": "10",
                                        "salary_amount": "100",
                                        "salary_accrued_at": "29.05.2026 12:00",
                                    }
                                ],
                            },
                        }
                    ]
                }
            ),
            "/api/get_employee_salary_ledger": _ok(
                {
                    "employee_id": "emp-1",
                    "employee_name": "Иван Мастер",
                    "accrued_total": "100",
                    "payout_total": "0",
                    "advance_total": "0",
                    "balance_total": "100",
                    "journal_total": 0,
                    "journal_rows": [],
                }
            ),
        }

        def fake_urlopen(request, timeout):
            _ = timeout
            return FakeResponse(responses[urlparse(request.full_url).path])

        result = module.build_payroll_audit(
            "https://crm.autostopcrm.ru",
            months_back=1,
            ledger_months=6,
            urlopen=fake_urlopen,
            reference=datetime(2026, 5, 29),
        )

        self.assertNotIn(
            "payroll_work_salary_formula_mismatch",
            {item["code"] for item in result["issues"]},
        )

    def test_main_reports_invalid_json_without_traceback(self) -> None:
        module = load_payroll_audit_report_module()
        output = StringIO()

        with (
            patch.object(sys, "argv", ["payroll_audit_report.py"]),
            patch.object(
                module,
                "build_payroll_audit",
                side_effect=json.JSONDecodeError("bad json", "{", 0),
            ),
            redirect_stdout(output),
        ):
            exit_code = module.main()

        payload = json.loads(output.getvalue())
        self.assertEqual(exit_code, 2)
        self.assertFalse(payload["ok"])
        self.assertIn("bad json", payload["error"])

    def test_cli_numeric_bounds_reject_huge_values(self) -> None:
        module = load_payroll_audit_report_module()

        self.assertEqual(module._bounded_int(1e308, default=1, minimum=1, maximum=24), 24)
        self.assertEqual(module._bounded_int(-1e308, default=1, minimum=1, maximum=24), 1)
        self.assertEqual(module._bounded_int("bad", default=6, minimum=1, maximum=24), 6)
        self.assertEqual(module._bounded_timeout_seconds(1e308), 300.0)
        self.assertEqual(module._bounded_timeout_seconds(0), 1.0)
        self.assertEqual(module._bounded_timeout_seconds("bad"), 15.0)


if __name__ == "__main__":
    unittest.main()
