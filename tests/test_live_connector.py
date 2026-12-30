from __future__ import annotations

import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "check_live_connector.py"


def load_live_connector_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_live_connector_for_tests", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load check_live_connector.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LegacyConsoleStdout:
    encoding = "cp1251"

    def __init__(self) -> None:
        self.buffer = io.BytesIO()

    def write(self, text: str) -> None:
        self.buffer.write(text.encode(self.encoding))


class FakeResponse:
    def __init__(
        self,
        payload: bytes,
        *,
        status: int = 200,
        url: str = "http://example.test",
        content_type: str = "text/html; charset=utf-8",
        headers: dict[str, str] | None = None,
    ) -> None:
        self._payload = payload
        self.status = status
        self._url = url
        self.headers = {"Content-Type": content_type}
        self.headers.update(headers or {})

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        _ = (exc_type, exc, tb)

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            return self._payload
        return self._payload[:size]

    def geturl(self) -> str:
        return self._url


class OversizedResponse(FakeResponse):
    def __init__(self, *, status: int = 200) -> None:
        super().__init__(b"", status=status)

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = 1
        return b"x" * size


class LiveConnectorMcpTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_probe_requires_backend_checks_and_reports_maintenance_separately(self):
        module = load_live_connector_module()
        names = (
            "ping_connector",
            "agent_bootstrap",
            "agent_board_digest",
            "get_runtime_status",
            "get_connector_identity",
            *(f"synthetic_tool_{index}" for index in range(19)),
        )
        metadata = {"securitySchemes": [{"type": "oauth2", "scopes": module.DEFAULT_KANBAN_SCOPES}]}
        tools = SimpleNamespace(tools=[SimpleNamespace(name=name, meta=metadata) for name in names])
        for condition in ("ready", "maintenance", "legacy", "health_failed", "context_failed"):
            with self.subTest(condition=condition):
                runtime = {
                    "api_health": {"status": "ok", "maintenance_mode": condition == "maintenance"},
                    "board_context": {"context": {}},
                }
                if condition == "health_failed":
                    runtime.update(api_health=None, api_health_error={"code": "synthetic"})
                if condition == "context_failed":
                    runtime.update(board_context=None, board_context_error={"code": "synthetic"})
                readiness = "ready" if condition == "ready" else "degraded"
                payload = {
                    "ok": True,
                    "status": readiness,
                    "data": {"runtime_status": runtime},
                }
                if condition == "legacy":
                    payload.pop("status")

                async def call_tool(name, _arguments):
                    return SimpleNamespace(
                        isError=False,
                        structuredContent=payload if name == "get_runtime_status" else {"ok": True},
                    )

                session = SimpleNamespace(
                    list_tools=AsyncMock(return_value=tools), call_tool=call_tool
                )
                result = await module._collect_mcp_probe_result(session, {"checked": True})
                confirmed = condition in ("ready", "maintenance", "legacy")
                self.assertEqual(confirmed, result["runtime_ok"])
                self.assertEqual(confirmed, result["ok"])
                self.assertEqual(payload, result["runtime_data"])
                if confirmed:
                    output = io.StringIO()
                    with patch.object(sys, "stdout", output):
                        module._print_mcp(result)
                    if condition == "legacy":
                        self.assertIn("runtime_status: ok", output.getvalue())
                    else:
                        self.assertIn(f"runtime_readiness: {readiness}", output.getvalue())
                else:
                    self.assertEqual("mcp_runtime_probe_failed", result["error"])


class LiveConnectorSessionTests(unittest.TestCase):
    url = "http://127.0.0.1:41731"

    def setUp(self):
        self.module = load_live_connector_module()
        self.calls = []
        self.failed_route = ""
        self.bearer = "synthetic-bearer"

    def request(self, base_url, path, *, headers=None, bearer_token=None, **kwargs):
        route = path.split("?")[0].removeprefix("/api/")
        self.calls.append(route)
        if route in ("get_cards", "create_sticky"):
            self.assertIsNone(headers)
            self.assertIsNone(bearer_token)
            return 401, {"ok": False, "error": {"code": "unauthorized"}}
        self.assertEqual(base_url, self.url)
        self.assertEqual(bearer_token, self.bearer or None)
        if route in ("login_operator", "health"):
            self.assertIsNone(headers)
        elif headers != {"X-Operator-Session": "synthetic-session"}:
            return 401, {"ok": False, "error": {"code": "unauthorized"}}
        if route == self.failed_route:
            return 503, {"ok": False, "error": {"message": "synthetic-private"}}
        if self.failed_route == "exception-" + route:
            raise OSError("synthetic-private")
        if route == "logout_operator":
            self.assertEqual(kwargs["method"], "POST")
        data = {
            "login_operator": {"session": {"token": "synthetic-session"}},
            "logout_operator": {"logged_out": self.failed_route != "logout_not_confirmed"},
            "get_operator_profile": {"user": {"is_admin": True}, "security": {}},
            "list_operator_users": {"users": [{"name": "synthetic-private"}]},
            "get_board_snapshot": {"cards": [{"title": "synthetic-private"}]},
            "get_gpt_wall": {"meta": {"active_cards": 1}},
            "list_repair_orders": {"repair_orders": [{"id": "synthetic-private"}]},
        }
        return 200, {"ok": True, "data": data.get(route, {})}

    def probe(self, *, credentials=True):
        module = self.module
        output = io.StringIO()
        arguments = [
            "check_live_connector.py",
            "--strict",
            "--json",
            "--expect-admin",
            "--local-api-url",
            self.url,
            "--site-url",
            "https://synthetic.invalid",
        ]
        with (
            patch.object(module, "_api_request", side_effect=self.request),
            patch.object(
                module, "load_settings", return_value=module.IntegrationSettings.defaults()
            ),
            patch.object(module, "_resolve_local_api_token", return_value=self.bearer),
            patch.object(module, "_resolve_mcp_token", return_value=""),
            patch.object(module, "check_site", return_value={"ok": True, "checked": True}),
            patch.object(
                module,
                "check_mcp",
                return_value={
                    "ok": True,
                    "checked": True,
                    "digest_data": {"card": "synthetic-private"},
                    "runtime_data": {"status": "degraded"},
                },
            ),
            patch.dict(
                module.os.environ,
                {
                    "AUTOSTOP_SMOKE_OPERATOR_USERNAME": "synthetic-user" if credentials else "",
                    "AUTOSTOP_SMOKE_OPERATOR_PASSWORD": "synthetic-password" if credentials else "",
                },
            ),
            patch.object(sys, "argv", arguments),
            patch.object(sys, "stdout", output),
        ):
            code = module.main()
        return code, json.loads(output.getvalue())

    def test_local_session_reads_board_once_and_keeps_public_checks_anonymous(self):
        code, data = self.probe()
        self.assertEqual(code, 0)
        self.assertTrue(data["operator_auth"]["logout_ok"])
        self.assertEqual(data["api_surface"]["summary"]["snapshot_cards"], 1)
        self.assertEqual(data["mcp_surface"]["runtime_readiness"], "degraded")
        self.assertTrue(data["public_read_protection"]["ok"])
        self.assertTrue(data["public_write_protection"]["ok"])
        self.assertEqual(self.calls.count("login_operator"), 1)
        self.assertEqual(self.calls.count("logout_operator"), 1)
        for name in (
            "get_board_context",
            "get_board_snapshot",
            "get_gpt_wall",
            "list_repair_orders",
        ):
            self.assertEqual(self.calls.count(name), 1)
            self.assertLess(self.calls.index("login_operator"), self.calls.index(name))
            self.assertLess(self.calls.index(name), self.calls.index("logout_operator"))
        self.assertNotIn("synthetic-", json.dumps(data))

    def test_local_operator_without_service_bearer(self):
        self.bearer = ""
        code, data = self.probe()
        self.assertEqual(code, 0)
        self.assertEqual(data["api_surface"]["statuses"]["board_snapshot"], 200)
        self.assertTrue(data["operator_auth"]["logout_ok"])

    def test_expect_admin_requires_credentials_even_if_service_reads_succeed(self):
        with patch.object(
            self.module, "check_api_surface", return_value={"ok": True, "checked": True}
        ):
            code, data = self.probe(credentials=False)
        self.assertEqual(code, 1)
        self.assertNotIn("login_operator", self.calls)
        self.assertFalse(data["operator_auth"]["checked"])

    def test_failures_stay_visible_and_only_issued_session_is_closed(self):
        for fail in (
            "login_operator",
            "get_operator_profile",
            "list_operator_users",
            "get_board_snapshot",
            "exception-get_gpt_wall",
            "logout_operator",
            "exception-logout_operator",
            "logout_not_confirmed",
        ):
            with self.subTest(route=fail):
                self.calls.clear()
                self.failed_route = fail
                code, data = self.probe()
                self.assertEqual(code, 1)
                self.assertEqual(self.calls.count("logout_operator"), int(fail != "login_operator"))
                if fail in ("login_operator", "get_operator_profile", "list_operator_users"):
                    self.assertNotIn("get_board_context", self.calls)
                if fail in ("get_board_snapshot", "exception-get_gpt_wall"):
                    self.assertTrue(data["operator_auth"]["ok"])
                    self.assertFalse(data["api_surface"]["ok"])
                else:
                    self.assertFalse(data["operator_auth"]["ok"])
                self.assertNotIn("synthetic-", json.dumps(data))


class LiveConnectorOutputTests(unittest.TestCase):
    def test_emit_output_writes_json_as_utf8_even_on_legacy_console(self) -> None:
        module = load_live_connector_module()
        fake_stdout = LegacyConsoleStdout()
        payload = json.dumps(
            {"ok": True, "message": "Проверка MCP 🚗", "amount": "100 ₽"},
            ensure_ascii=False,
        )

        with patch.object(sys, "stdout", fake_stdout):
            module._emit_output(payload)

        raw = fake_stdout.buffer.getvalue()
        self.assertTrue(raw.endswith(b"\n"))
        self.assertEqual(json.loads(raw.decode("utf-8")), json.loads(payload))

    def test_api_request_rejects_oversized_response(self) -> None:
        module = load_live_connector_module()

        with patch.object(
            module,
            "_urlopen_no_redirect",
            return_value=OversizedResponse(),
        ):
            with self.assertRaisesRegex(ValueError, "Live connector response is too large"):
                module._api_request("http://127.0.0.1:41731", "/api/health")

    def test_api_request_rejects_nonstandard_json_constants(self) -> None:
        module = load_live_connector_module()

        with patch.object(
            module,
            "_urlopen_no_redirect",
            return_value=FakeResponse(b'{"ok": true, "score": NaN}'),
        ):
            with self.assertRaisesRegex(ValueError, "Unsupported JSON constant: NaN"):
                module._api_request("http://127.0.0.1:41731", "/api/health")

    def test_api_request_rejects_deeply_nested_json_response(self) -> None:
        module = load_live_connector_module()
        deep_json = ("[" * 5000 + "0" + "]" * 5000).encode("utf-8")

        with patch.object(
            module,
            "_urlopen_no_redirect",
            return_value=FakeResponse(deep_json),
        ):
            with self.assertRaisesRegex(ValueError, "API response JSON is too deeply nested"):
                module._api_request("http://127.0.0.1:41731", "/api/health")

    def test_api_request_rejects_non_object_json_response(self) -> None:
        module = load_live_connector_module()

        with patch.object(
            module,
            "_urlopen_no_redirect",
            return_value=FakeResponse(b"[]"),
        ):
            with self.assertRaisesRegex(ValueError, "API response must be a JSON object"):
                module._api_request("http://127.0.0.1:41731", "/api/health")

    def test_api_request_rejects_redirect_response(self) -> None:
        module = load_live_connector_module()
        redirect = module.urllib.error.HTTPError(
            url="http://127.0.0.1:41731/api/login_operator",
            code=302,
            msg="Found",
            hdrs={"Location": "https://example.test/login"},
            fp=None,
        )

        with patch.object(module, "_urlopen_no_redirect", side_effect=redirect):
            with self.assertRaisesRegex(ValueError, "API request redirected"):
                module._api_request(
                    "http://127.0.0.1:41731",
                    "/api/login_operator",
                    method="POST",
                    payload={"username": "admin", "password": "secret"},
                )

    def test_check_api_surface_uses_compact_read_routes(self) -> None:
        module = load_live_connector_module()
        calls: list[str] = []

        def fake_api_request(base_url: str, path: str, **kwargs):
            self.assertEqual(base_url, "http://127.0.0.1:41731")
            self.assertIsNone(kwargs.get("bearer_token"))
            calls.append(path)
            if path == "/api/get_board_context":
                return 200, {
                    "ok": True,
                    "data": {"context": {"board_name": "AutoStop", "columns_total": 3}},
                }
            if path == "/api/get_board_snapshot?compact=1&include_archive=0":
                return 200, {"ok": True, "data": {"cards": [], "columns": []}}
            if path == "/api/get_gpt_wall?compact=1&include_archived=0&event_limit=10":
                return 200, {"ok": True, "data": {"meta": {"active_cards": 0}}}
            if path == "/api/list_repair_orders?compact=true&redact_private=true":
                return 200, {"ok": True, "data": {"repair_orders": []}}
            return 200, {"ok": True, "data": {}}

        with patch.object(module, "_api_request", side_effect=fake_api_request):
            result = module.check_api_surface("http://127.0.0.1:41731")

        self.assertTrue(result["ok"])
        self.assertIn("/api/get_board_snapshot?compact=1&include_archive=0", calls)
        self.assertIn("/api/get_gpt_wall?compact=1&include_archived=0&event_limit=10", calls)
        self.assertIn("/api/list_repair_orders?compact=true&redact_private=true", calls)
        self.assertNotIn("/api/get_board_snapshot", calls)
        self.assertNotIn("/api/get_gpt_wall", calls)
        self.assertNotIn("/api/list_repair_orders", calls)

    def test_unconfigured_api_and_mcp_surfaces_are_printed_as_skipped(self) -> None:
        module = load_live_connector_module()
        api_surface = module.check_api_surface("")
        api_surface.update(
            {
                "base_url": "https://crm.autostopcrm.ru",
                "surface_kind": "public",
                "error": "public_api_credentials_not_provided",
            }
        )
        mcp_surface = {
            "checked": False,
            "ok": False,
            "mcp_url": "",
            "error": "mcp_check_skipped",
        }

        output = io.StringIO()
        with patch.object(sys, "stdout", output):
            module._print_api_surface(api_surface)
            module._print_mcp(mcp_surface)

        printed = output.getvalue()
        self.assertEqual(printed.count("status: skipped"), 2)
        self.assertNotIn("status: failed", printed)
        self.assertIn("public_api_credentials_not_provided", printed)
        self.assertIn("mcp_check_skipped", printed)

    def test_check_site_rejects_redirect_without_following_it(self) -> None:
        module = load_live_connector_module()
        redirect = module.urllib.error.HTTPError(
            url="http://example.test/",
            code=302,
            msg="Found",
            hdrs={"Location": "https://example.test/login"},
            fp=None,
        )

        with (
            patch.object(module, "_urlopen_no_redirect", side_effect=redirect) as opener,
            patch.object(module.urllib.request, "urlopen") as urlopen,
        ):
            result = module.check_site("http://example.test")

        self.assertFalse(result["ok"])
        self.assertEqual(result["status_code"], 302)
        self.assertEqual(result["error"], "site_probe_redirected")
        self.assertEqual(opener.call_count, 1)
        urlopen.assert_not_called()

    def test_check_site_follows_same_origin_fingerprinted_board_script_contract(self) -> None:
        module = load_live_connector_module()
        script = b'fetch("/api/login_operator")'
        digest = module.hashlib.sha256(script).hexdigest()
        site_url = "https://crm.example.test"
        asset_url = f"{site_url}/assets/board.{digest}.js"
        document = (
            "<html><head><title>AutoStop CRM</title></head>"
            f'<body><script defer src="/assets/board.{digest}.js"></script></body></html>'
        ).encode()
        responses = (
            FakeResponse(
                document,
                url=f"{site_url}/",
                headers={"Content-Type": "text/html; charset=utf-8"},
            ),
            FakeResponse(
                script,
                url=asset_url,
                headers={"Content-Type": "application/javascript; charset=utf-8"},
            ),
        )

        with (
            patch.object(module, "BOARD_WEB_APP_JS_PATH", f"/assets/board.{digest}.js"),
            patch.object(module, "_urlopen_no_redirect", side_effect=responses) as opener,
        ):
            result = module.check_site(site_url, expect_https=True)

        self.assertTrue(result["ok"])
        self.assertTrue(result["contains_login_route"])
        self.assertEqual(result["login_route_source"], "asset")
        self.assertEqual(result["asset_probe_url"], asset_url)
        self.assertEqual(result["script_assets_checked"], 1)
        self.assertIsNone(result["script_asset_error"])
        self.assertEqual(opener.call_count, 2)

    def test_check_site_does_not_fetch_cross_origin_board_script(self) -> None:
        module = load_live_connector_module()
        digest = module.hashlib.sha256(b'fetch("/api/login_operator")').hexdigest()
        site_url = "https://crm.example.test"
        document = (
            "<html><head><title>AutoStop CRM</title></head>"
            f'<body><script src="https://cdn.example.test/assets/board.{digest}.js">'
            "</script></body></html>"
        ).encode()

        with (
            patch.object(module, "BOARD_WEB_APP_JS_PATH", f"/assets/board.{digest}.js"),
            patch.object(
                module,
                "_urlopen_no_redirect",
                return_value=FakeResponse(
                    document,
                    url=f"{site_url}/",
                    headers={"Content-Type": "text/html; charset=utf-8"},
                ),
            ) as opener,
        ):
            result = module.check_site(site_url, expect_https=True)

        self.assertFalse(result["ok"])
        self.assertFalse(result["contains_login_route"])
        self.assertEqual(result["script_assets_checked"], 0)
        self.assertEqual(result["script_asset_error"], "board_script_not_found")
        self.assertEqual(opener.call_count, 1)

    def test_check_site_does_not_follow_unfingerprinted_asset(self) -> None:
        module = load_live_connector_module()
        site_url = "https://crm.example.test"
        document = (
            b"<html><head><title>AutoStop CRM</title></head>"
            b'<body><script src="/assets/board.js"></script></body></html>'
        )

        with patch.object(
            module,
            "_urlopen_no_redirect",
            return_value=FakeResponse(document, url=f"{site_url}/"),
        ) as opener:
            result = module.check_site(site_url, expect_https=True)

        self.assertFalse(result["ok"])
        self.assertFalse(result["contains_login_route"])
        self.assertEqual(result["asset_probe_url"], "")
        self.assertEqual(result["script_assets_checked"], 0)
        self.assertEqual(result["script_asset_error"], "board_script_not_found")
        self.assertEqual(opener.call_count, 1)

    def test_check_site_rejects_board_script_with_wrong_fingerprint(self) -> None:
        module = load_live_connector_module()
        site_url = "https://crm.example.test"
        asset_url = f"{site_url}/assets/board.{'c' * 64}.js"
        document = (
            "<html><head><title>AutoStop CRM</title></head>"
            f'<body><script src="{asset_url}"></script></body></html>'
        ).encode()
        responses = (
            FakeResponse(
                document,
                url=f"{site_url}/",
                headers={"Content-Type": "text/html; charset=utf-8"},
            ),
            FakeResponse(
                b'fetch("/api/login_operator")',
                url=asset_url,
                headers={"Content-Type": "application/javascript; charset=utf-8"},
            ),
        )

        with (
            patch.object(module, "BOARD_WEB_APP_JS_PATH", f"/assets/board.{'c' * 64}.js"),
            patch.object(module, "_urlopen_no_redirect", side_effect=responses),
        ):
            result = module.check_site(site_url, expect_https=True)

        self.assertFalse(result["ok"])
        self.assertFalse(result["contains_login_route"])
        self.assertEqual(result["script_assets_checked"], 1)
        self.assertEqual(result["script_asset_error"], "board_script_fingerprint_mismatch")

    def test_check_site_accepts_current_external_board_shell(self) -> None:
        module = load_live_connector_module()
        from minimal_kanban.web_assets import (
            BOARD_WEB_APP_HTML,
            BOARD_WEB_APP_JS,
            BOARD_WEB_APP_JS_PATH,
        )

        site_url = "https://crm.example.test"
        responses = (
            FakeResponse(
                BOARD_WEB_APP_HTML.encode(),
                url=f"{site_url}/",
                headers={"Content-Type": "text/html; charset=utf-8"},
            ),
            FakeResponse(
                BOARD_WEB_APP_JS.encode(),
                url=f"{site_url}{BOARD_WEB_APP_JS_PATH}",
                headers={"Content-Type": "application/javascript; charset=utf-8"},
            ),
        )

        with patch.object(module, "_urlopen_no_redirect", side_effect=responses):
            result = module.check_site(site_url, expect_https=True)

        self.assertTrue(result["ok"])
        self.assertEqual(result["login_route_source"], "asset")
        self.assertEqual(result["asset_probe_url"], f"{site_url}{BOARD_WEB_APP_JS_PATH}")
        self.assertEqual(result["script_assets_checked"], 1)

    def test_check_site_keeps_support_for_inline_login_route(self) -> None:
        module = load_live_connector_module()
        site_url = "https://crm.example.test"
        document = (
            b"<html><head><title>AutoStop CRM</title></head>"
            b'<body><script>fetch("/api/login_operator")</script></body></html>'
        )

        with patch.object(
            module,
            "_urlopen_no_redirect",
            return_value=FakeResponse(
                document,
                url=f"{site_url}/",
                headers={"Content-Type": "text/html; charset=utf-8"},
            ),
        ) as opener:
            result = module.check_site(site_url, expect_https=True)

        self.assertTrue(result["ok"])
        self.assertEqual(result["login_route_source"], "html")
        self.assertEqual(result["script_assets_checked"], 0)
        self.assertEqual(opener.call_count, 1)

    def test_url_helpers_handle_malformed_urls_without_crashing(self) -> None:
        module = load_live_connector_module()

        self.assertEqual(module._fallback_http_url("https://[::1"), "")
        self.assertEqual(module._classify_probe_url("http://[::1"), "unknown")
        self.assertEqual(module._classify_probe_url("http://localhost.:41731"), "local")

        result = module.check_site("http://[::1", expect_https=True)

        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "site_url_invalid")

    def test_json_dumps_sanitizes_non_finite_numbers(self) -> None:
        module = load_live_connector_module()

        encoded = module._json_dumps({"ok": True, "score": float("nan"), "items": [float("inf")]})

        self.assertEqual(json.loads(encoded), {"ok": True, "score": None, "items": [None]})
        self.assertNotIn("NaN", encoded)
        self.assertNotIn("Infinity", encoded)

    def test_json_dumps_handles_self_referential_payload(self) -> None:
        module = load_live_connector_module()
        payload: dict[str, object] = {"ok": True}
        payload["self"] = payload

        encoded = module._json_dumps(payload)
        decoded = json.loads(encoded)
        node = decoded
        for _ in range(9):
            node = node["self"]

        self.assertIsInstance(node, str)

    def test_load_settings_uses_defaults_for_oversized_settings_file(self) -> None:
        module = load_live_connector_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_file = Path(temp_dir) / "settings.json"
            settings_file.write_text("x" * 16, encoding="utf-8")

            with (
                patch.object(module, "LIVE_CONNECTOR_SETTINGS_MAX_BYTES", 8),
                patch.object(module, "get_settings_file", return_value=settings_file),
            ):
                settings = module.load_settings()

        self.assertEqual(settings, module.IntegrationSettings.defaults())


if __name__ == "__main__":
    unittest.main()
