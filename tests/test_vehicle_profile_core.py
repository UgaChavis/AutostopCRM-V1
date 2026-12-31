from __future__ import annotations

import unittest
from unittest.mock import patch

if __package__:
    from tests.source_path_support import ensure_source_path
else:
    from source_path_support import ensure_source_path

ensure_source_path()

from minimal_kanban.services.vehicle_profile_service import VehicleProfileService  # noqa: E402
from minimal_kanban.vehicle_profile import (  # noqa: E402
    VehicleProfile,
    normalize_source_confidence,
    normalize_vehicle_float,
    normalize_vehicle_int,
)


class VehicleProfileCoreTests(unittest.TestCase):
    def test_numeric_normalizers_reject_non_finite_and_pathological_values(self) -> None:
        self.assertIsNone(normalize_vehicle_float("9" * 400))
        self.assertIsNone(normalize_vehicle_float("1e309"))
        self.assertIsNone(normalize_vehicle_float(float("inf")))
        self.assertIsNone(normalize_vehicle_int("9" * 20))
        self.assertEqual(normalize_source_confidence("nan"), 0.0)
        self.assertEqual(normalize_source_confidence(float("inf")), 0.0)

    def test_to_dict_normalizes_direct_dataclass_meta_values(self) -> None:
        profile = VehicleProfile(
            customer_phone="+7 900 111-22-33",
            customer_phones="+7 901 222-33-44",  # type: ignore[arg-type]
            source_confidence=float("nan"),
            source_links_or_refs="https://one.example\nhttps://two.example",  # type: ignore[arg-type]
            manual_fields="vin make_display unknown",  # type: ignore[arg-type]
            autofilled_fields="model_display",  # type: ignore[arg-type]
            tentative_fields={"bad": "value"},  # type: ignore[arg-type]
            field_sources=["bad"],  # type: ignore[arg-type]
            warnings="duplicate warning",  # type: ignore[arg-type]
        )

        payload = profile.to_dict()
        compact = profile.to_compact_dict()

        self.assertEqual(
            payload["customer_phones"],
            ["+7 900 111-22-33", "+7 901 222-33-44"],
        )
        self.assertEqual(payload["source_confidence"], 0.0)
        self.assertEqual(
            payload["source_links_or_refs"],
            ["https://one.example", "https://two.example"],
        )
        self.assertEqual(payload["manual_fields"], ["vin", "make_display"])
        self.assertEqual(payload["autofilled_fields"], ["model_display"])
        self.assertEqual(payload["tentative_fields"], [])
        self.assertEqual(payload["field_sources"], {})
        self.assertEqual(payload["warnings"], ["duplicate warning"])
        self.assertEqual(compact["manual_fields"], ["vin", "make_display"])

    def test_compact_profile_does_not_prepare_contact_data_for_the_board(self) -> None:
        profile = VehicleProfile(
            vin=" xx-00 ",
            customer_name="Private",
            customer_phones=["+7 000 000-00-00"],
            source_links_or_refs=["internal"],
            warnings=["Check"],
            manual_fields=["vin", "vin"],
        )
        full = profile.to_dict()
        with patch(
            "minimal_kanban.vehicle_profile.normalize_vehicle_phones",
            side_effect=AssertionError("compact profiles do not include phones"),
        ):
            compact = profile.to_compact_dict()
        self.assertEqual(compact["vin"], "XX00")
        self.assertEqual(compact["warnings"], full["warnings"])
        self.assertEqual(compact["manual_fields"], ["vin"])
        self.assertTrue(compact["has_any_data"])
        self.assertNotIn("customer_phones", compact)
        self.assertNotIn("customer_name", compact)
        self.assertNotIn("source_links_or_refs", compact)
        compact["warnings"].append("local")
        compact["manual_fields"].clear()
        self.assertEqual(profile.to_compact_dict(), {key: full[key] for key in compact})

    def test_finalize_profile_metadata_rejects_non_finite_confidence(self) -> None:
        service = VehicleProfileService()
        profile = VehicleProfile(make_display="Toyota", source_confidence=float("inf"))

        finalized = service.finalize_profile_metadata(profile)

        self.assertEqual(finalized.source_confidence, 0.95)


if __name__ == "__main__":
    unittest.main()
