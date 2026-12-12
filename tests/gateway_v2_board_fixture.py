from __future__ import annotations

import base64
import json
from decimal import Decimal

from tests.gateway_v2_read_contracts import fake_board_cards


class FakeBoardApi:
    base_url = "http://127.0.0.1:41731"

    def __init__(self) -> None:
        self.raw_requests: list[dict] = []
        self.card_updated_at = "2026-07-11T00:00:00+00:00"
        self.cashbox_updated_at = "2026-07-11T00:00:00+00:00"
        self.card_ai_state = {
            "ai_autofill_active": False,
            "ai_autofill_until": "",
            "ai_next_run_at": "",
            "ai_autofill_prompt": "",
            "last_card_fingerprint": "",
            "ai_run_count": 0,
        }
        self.operator_activities: list[dict] = []
        self.repair_order_payments: list[dict] = []
        self.cash_transactions: list[dict] = []
        self.manager_operations: list[dict] = []
        self.created_clients: dict[str, dict] = {}
        self.created_cards: dict[str, dict] = {}
        self.completion_act_forms: dict[str, dict] = {}
        self.repair_order_read_options: list[bool | None] = []

    def get_board_context(self) -> dict:
        return {
            "ok": True,
            "data": {
                "context": {
                    "columns_total": 2,
                    "active_cards_total": 3,
                    "archived_cards_total": 1,
                    "stickies_total": 0,
                }
            },
        }

    def get_board_event_page(
        self,
        *,
        cursor: str | None = None,
        limit: int = 200,
        include_archived: bool = True,
    ) -> dict:
        del cursor, limit, include_archived
        return {
            "ok": True,
            "data": {
                "events": [],
                "next_cursor": None,
                "has_more": False,
                "total_count": 0,
                "schema_version": "board_event_page.v1",
            },
        }

    def health(self) -> dict:
        return {"ok": True, "data": {"status": "healthy"}}

    get_cards = fake_board_cards

    def search_cards(self, **arguments: object) -> dict:
        limit = arguments.get("limit")
        return self.get_cards(limit=limit if isinstance(limit, int) else None)

    def list_inventory_items(self, **_: object) -> dict:
        return {"ok": True, "data": {"items": [{"id": "inventory-1", "name": "Filter"}]}}

    def get_card(self, card_id: str) -> dict:
        if card_id in self.created_cards:
            return {
                "ok": True,
                "data": {"card": dict(self.created_cards[card_id])},
            }
        return {
            "ok": True,
            "data": {
                "card": {
                    "id": card_id,
                    "title": "Task",
                    "updated_at": self.card_updated_at,
                    **self.card_ai_state,
                }
            },
        }

    def list_repair_orders(
        self,
        *,
        limit: int | None = None,
        status: str | None = None,
        card_id: str | None = None,
        number: str | None = None,
        query: str | None = None,
        compact: bool | None = None,
        redact_private: bool | None = None,
    ) -> dict:
        del compact, redact_private
        rows = [
            {
                "card_id": "11111111-1111-4111-8111-111111111118",
                "number": "18",
                "status": "open",
                "title": "Основной заказ",
            },
            {
                "card_id": "99999999-9999-4999-8999-999999999999",
                "number": "99",
                "status": "closed",
                "title": "В тексте упомянут заказ 18",
            },
        ]
        if status and status != "all":
            rows = [row for row in rows if row["status"] == status]
        if card_id:
            rows = [row for row in rows if row["card_id"] == card_id]
        if number:
            rows = [row for row in rows if row["number"] == number]
        if query:
            normalized = query.casefold()
            rows = [
                row for row in rows if normalized in json.dumps(row, ensure_ascii=False).casefold()
            ]
        return {
            "ok": True,
            "data": {
                "repair_orders": rows[: limit or 300],
                "meta": {
                    "applied_filters": {
                        **({"card_id": card_id} if card_id else {}),
                        **({"number": number} if number else {}),
                        "status": status or "open",
                    }
                },
            },
        }

    def get_client(
        self,
        client_id: str,
        *,
        order_limit: int | None = None,
        strict_client_links: bool | None = None,
    ) -> dict:
        del order_limit, strict_client_links
        client = self.created_clients.get(client_id)
        if client is None:
            return {"ok": False, "error": {"code": "not_found"}}
        return {"ok": True, "data": {"client": dict(client)}}

    def create_client(self, client: dict, *, actor_name: str | None = None) -> dict:
        del actor_name
        client_id = f"client-created-{len(self.created_clients) + 1}"
        created = {
            "id": client_id,
            "client_type": "person",
            "display_name": "",
            "vehicles": [],
            **dict(client),
            "updated_at": "2026-07-28T20:00:00+00:00",
        }
        self.created_clients[client_id] = created
        return {
            "ok": True,
            "data": {"client": dict(created), "meta": {"created": True}},
        }

    def create_card(
        self,
        *,
        vehicle: str = "",
        title: str,
        description: str = "",
        column: str | None = None,
        tags: list[str | dict] | None = None,
        deadline: dict | None = None,
        vehicle_profile: dict | None = None,
        actor_name: str | None = None,
        client_id: str | None = None,
        client_vehicle_id: str | None = None,
        expected_client_updated_at: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict:
        del actor_name
        card_id = f"card-created-{len(self.created_cards) + 1}"
        created = {
            "id": card_id,
            "vehicle": vehicle,
            "title": title,
            "description": description,
            "column": column or "inbox",
            "tags": list(tags or []),
            "deadline": dict(deadline or {}),
            "vehicle_profile": dict(vehicle_profile or {}),
            "client_id": client_id or "",
            "client_vehicle_id": client_vehicle_id or "",
            "updated_at": "2026-07-28T20:01:00+00:00",
        }
        self.created_cards[card_id] = created
        return {"ok": True, "data": {"card": dict(created)}}

    def link_card_to_client(
        self,
        card_id: str,
        client_id: str,
        *,
        expected_card_updated_at: str,
        expected_client_updated_at: str,
        client_vehicle_id: str | None = None,
        create_vehicle_from_card: bool = False,
        sync_vehicle_fields: bool = True,
        sync_fields: bool = True,
        overwrite_card_fields: bool = False,
        actor_name: str | None = None,
    ) -> dict:
        del (
            create_vehicle_from_card,
            sync_vehicle_fields,
            sync_fields,
            overwrite_card_fields,
            actor_name,
        )
        card = self.created_cards[card_id]
        client = self.created_clients[client_id]
        if card["updated_at"] != expected_card_updated_at:
            return {"ok": False, "error": {"code": "card_update_conflict"}}
        if client["updated_at"] != expected_client_updated_at:
            return {"ok": False, "error": {"code": "client_update_conflict"}}
        card["client_id"] = client_id
        card["client_vehicle_id"] = client_vehicle_id or ""
        card["updated_at"] = "2026-07-28T20:02:00+00:00"
        return {
            "ok": True,
            "data": {
                "card": dict(card),
                "client": dict(client),
                "meta": {"changed": True, "client_vehicle_id": card["client_vehicle_id"]},
            },
        }

    def get_card_context(
        self,
        card_id: str,
        *,
        event_limit: int = 10,
        include_repair_order_text: bool = False,
        read_only: bool | None = None,
        strict_client_links: bool | None = None,
    ) -> dict:
        del event_limit, include_repair_order_text, read_only, strict_client_links
        return {
            "ok": True,
            "data": {
                "card": {
                    "id": card_id,
                    "title": "Task",
                    "updated_at": self.card_updated_at,
                    "repair_order": {
                        "materials": [
                            {
                                "name": "Synthetic material",
                                "inventory_item_id": "inventory-1",
                                "inventory_movement_id": "movement-1",
                            }
                        ]
                    },
                }
            },
        }

    def get_shared_file_info(self, file_id: str) -> dict:
        if file_id == "missing-file":
            return {
                "ok": False,
                "error": {
                    "code": "not_found",
                    "message": "private backend error text",
                    "details": {"file_id": file_id},
                },
            }
        return {
            "ok": True,
            "data": {
                "file": {
                    "id": file_id,
                    "original_name": "fixture.pdf",
                    "updated_at": "2026-07-28T18:00:00+00:00",
                    "size_bytes": 42,
                    "exists_on_disk": True,
                }
            },
        }

    def create_document_without_card_pdf(self, **_: object) -> dict:
        return {
            "ok": True,
            "data": {
                "file_name": "synthetic.pdf",
                "mime_type": "application/pdf",
                "pdf_base64": base64.b64encode(b"%PDF-synthetic").decode("ascii"),
            },
        }

    def run_manager_operation(
        self,
        *,
        operation: str,
        payload: dict | None = None,
        mode: str = "dry_run",
        actor_name: str | None = None,
        limit: int | None = None,
    ) -> dict:
        del limit
        self.manager_operations.append(
            {"operation": operation, "payload": dict(payload or {}), "actor_name": actor_name}
        )
        return {
            "ok": True,
            "data": {
                "operation": operation,
                "payload": dict(payload or {}),
                "run": {"mode": mode},
                "verification": {"mode": mode, "checked": 3, "passed": True},
            },
        }

    def get_repair_order(self, card_id: str, *, create_if_missing: bool | None = None) -> dict:
        self.repair_order_read_options.append(create_if_missing)
        return {
            "ok": True,
            "data": {
                "card": {"id": card_id, "updated_at": self.card_updated_at},
                "repair_order": {
                    "number": "42",
                    "payments": [dict(item) for item in self.repair_order_payments],
                    "payment_summary": {"cash_due": "1000", "noncash_due": "1176.47"},
                },
            },
        }

    def get_cashbox(
        self,
        cashbox_id: str,
        *,
        transaction_id: str | None = None,
        transaction_limit: int | None = None,
        transaction_offset: int | None = None,
    ) -> dict:
        del transaction_limit, transaction_offset
        return {
            "ok": True,
            "data": {
                "cashbox": {
                    "id": cashbox_id,
                    "name": "Наличный",
                    "updated_at": self.cashbox_updated_at,
                },
                "transactions": [
                    dict(item)
                    for item in self.cash_transactions
                    if transaction_id is None or item["id"] == transaction_id
                ],
            },
        }

    def update_repair_order(
        self,
        *,
        card_id: str,
        repair_order: dict,
        expected_updated_at: str | None = None,
        expected_cashbox_id: str | None = None,
        expected_cashbox_updated_at: str | None = None,
        attestation_run_id: str | None = None,
        actor_name: str | None = None,
    ) -> dict:
        del actor_name, attestation_run_id
        if expected_updated_at != self.card_updated_at:
            return {"ok": False, "error": {"code": "card_update_conflict"}}
        if expected_cashbox_id != "cashbox-main":
            return {"ok": False, "error": {"code": "cashbox_not_found"}}
        if expected_cashbox_updated_at != self.cashbox_updated_at:
            return {"ok": False, "error": {"code": "cashbox_update_conflict"}}
        if "append_payment" in repair_order:
            self.repair_order_payments.append(dict(repair_order["append_payment"]))
        else:
            self.repair_order_payments = [dict(item) for item in repair_order.get("payments", [])]
        payment = self.repair_order_payments[-1]
        transaction_id = "cash-transaction-payment-1"
        payment["cash_transaction_id"] = transaction_id
        self.cash_transactions.append(
            {
                "id": transaction_id,
                "cashbox_id": payment["cashbox_id"],
                "amount": payment["amount"],
                "amount_minor": int(Decimal(payment["amount"]) * 100),
                "direction": "income",
            }
        )
        self.card_updated_at = "2026-07-11T00:01:00+00:00"
        self.cashbox_updated_at = "2026-07-11T00:01:00+00:00"
        return {
            "ok": True,
            "data": {
                "card": {"id": card_id, "updated_at": self.card_updated_at},
                "repair_order": {"payments": [dict(item) for item in self.repair_order_payments]},
            },
        }

    def _request(
        self,
        path: str,
        payload: dict | None = None,
        *,
        method: str = "POST",
        extra_headers: dict[str, str] | None = None,
    ) -> dict:
        self.raw_requests.append(
            {
                "path": path,
                "payload": dict(payload or {}),
                "method": method,
                "extra_headers": dict(extra_headers or {}),
            }
        )
        request_payload = dict(payload or {})
        if path == "/api/set_card_ai_autofill":
            if request_payload.get("expected_updated_at") != self.card_updated_at:
                return {"ok": False, "error": {"code": "card_update_conflict"}}
            if "enabled" in request_payload:
                self.card_ai_state["ai_autofill_active"] = bool(request_payload["enabled"])
            if "prompt" in request_payload:
                self.card_ai_state["ai_autofill_prompt"] = str(request_payload["prompt"])
            self.card_updated_at = "2026-07-11T00:01:00+00:00"
            return self.get_card(str(request_payload.get("card_id") or ""))
        if path == "/api/open_card":
            card_id = str(request_payload.get("card_id") or "")
            self.operator_activities.insert(
                0,
                {
                    "id": f"activity-{len(self.operator_activities) + 1}",
                    "username": "codex-owner-agent",
                    "module": "card",
                    "action": "card_opened",
                    "source": "mcp_agent_gateway_v2",
                    "object_type": "card",
                    "object_id": card_id,
                },
            )
            return self.get_card(card_id)
        if path == "/api/list_operator_activity":
            activities = [
                dict(item)
                for item in self.operator_activities
                if not request_payload.get("action")
                or item.get("action") == request_payload.get("action")
            ]
            return {"ok": True, "data": {"activities": activities}}
        if path == "/api/get_completion_act_form":
            card_id = str(request_payload.get("card_id") or "")
            record = self.completion_act_forms.get(card_id)
            return {
                "ok": True,
                "data": {
                    "card_id": card_id,
                    "form": dict((record or {}).get("form") or {}),
                    "draft": {
                        "exists": bool(record and record.get("exists")),
                        "version": int((record or {}).get("version") or 0),
                        "state": "active" if record and record.get("exists") else "absent",
                        "cycle_key": f"{card_id}:cycle",
                        "current_source_fingerprint": "0" * 64,
                    },
                },
            }
        if path in {
            "/api/save_completion_act_form",
            "/api/reset_completion_act_form",
        }:
            card_id = str(request_payload.get("card_id") or "")
            current = self.completion_act_forms.get(card_id) or {}
            current_version = int(current.get("version") or 0)
            if request_payload.get("expected_version") != current_version:
                return {
                    "ok": False,
                    "error": {"code": "completion_act_version_conflict"},
                }
            is_save = path == "/api/save_completion_act_form"
            if request_payload.get("dry_run") is True:
                current_form = dict(current.get("form") or {})
                return {
                    "ok": True,
                    "data": {
                        "card_id": card_id,
                        "form": current_form,
                        "draft": {
                            "exists": bool(current.get("exists")),
                            "version": current_version,
                            "cycle_key": f"{card_id}:cycle",
                        },
                        "dry_run": {
                            "validated": True,
                            "current_version": current_version,
                            "next_version": current_version + 1,
                            "changed_paths": ["form.basis"] if is_save else ["draft"],
                        },
                    },
                }
            record = {
                "exists": is_save,
                "version": current_version + 1,
                "form": dict(request_payload.get("form") or {}) if is_save else {},
            }
            self.completion_act_forms[card_id] = record
            return {
                "ok": True,
                "data": {
                    "card_id": card_id,
                    "form": dict(record["form"]),
                    "draft": {
                        "exists": record["exists"],
                        "version": record["version"],
                        "cycle_key": f"{card_id}:cycle",
                    },
                },
            }
        return {
            "ok": True,
            "data": {"path": path, "accepted": True},
            "meta": {"request_id": "fake-request"},
        }
