import unittest

from tests.source_path_support import ensure_source_path

ensure_source_path()
from minimal_kanban.mcp.store_gateway import (
    store_quote_conductor_safe_projection,
    store_quote_conductor_safe_verification,
)


class QuoteReadbackTests(unittest.TestCase):
    def test_decline_verified_readback_is_refs_only(self):
        reply = {
            "summary": {
                "phase": "decline_published",
                "revision_sha256": "b" * 64,
                "response": "private",
            },
            "verification": {"readback_verified": True, "customer": "private"},
        }
        assert store_quote_conductor_safe_projection(reply) == {
            "phase": "decline_published",
            "revision_sha256": "b" * 64,
        }
        assert store_quote_conductor_safe_verification(reply) == {"readback_verified": True}
        reply["summary"]["revision_sha256"] = "private"
        assert "revision_sha256" not in store_quote_conductor_safe_projection(reply)
