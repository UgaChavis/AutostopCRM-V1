"""Attachment bytes survive committed writes and are reclaimed on rejected CAS."""

from __future__ import annotations  # noqa: I001
import base64
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch

from tests.services_case import CardServiceCase

# CardServiceCase adds src/ to sys.path before application imports.
from minimal_kanban.services.card_service import CardService
from minimal_kanban.services.errors import ServiceError
from minimal_kanban.storage.json_store import JsonStore


class AttachmentWriteIntegrityTests(CardServiceCase):
    def setUp(self) -> None:
        super().setUp()
        self.service = self._build_service()
        self.card_id = self.service.create_card(
            {"title": "Synthetic attachments", "deadline": {"hours": 2}}
        )["card"]["id"]

    def upload(
        self,
        content: bytes = b"Synthetic attachment",
        file_name: str = "note.txt",
        service: CardService | None = None,
    ) -> dict[str, object]:
        return (service or self.service).add_card_attachment(
            {
                "card_id": self.card_id,
                "file_name": file_name,
                "mime_type": "text/plain",
                "content_base64": base64.b64encode(content).decode("ascii"),
            }
        )

    def peer(self) -> CardService:
        return CardService(
            JsonStore(self.state_file, self.logger),
            self.logger,
            attachments_dir=Path(self.temp_dir.name) / "attachments",
            repair_orders_dir=Path(self.temp_dir.name) / "repair-orders",
        )

    def files(self) -> list[Path]:
        return list((Path(self.temp_dir.name) / "attachments").rglob("*.txt"))

    def test_attachment_sync_failure_never_commits_metadata_or_removes_prior_bytes(self) -> None:
        self.upload(b"Kept")
        original = self.state_file.read_bytes()
        root = self.service._attachments_dir
        directory = root / self.card_id
        targets = ("file",) if os.name == "nt" else ("file", "directory", "root")
        sync = os.fsync

        for target in targets:
            with self.subTest(target=target):
                reached = []

                def fail_sync(fd: int) -> None:
                    paths = [(directory, "directory"), (root, "root")]
                    paths.extend((p, "file") for p in directory.glob(".*.tmp"))
                    for path, name in paths:
                        if os.path.samestat(os.fstat(fd), path.stat()):
                            reached.append(name)
                            if name == target:
                                raise OSError("attachment sync failed")
                    sync(fd)

                with (
                    patch.object(os, "fsync", side_effect=fail_sync),
                    self.assertRaisesRegex(OSError, "attachment sync failed"),
                ):
                    self.upload(b"Rejected")
                self.assertEqual(reached, list(targets[: targets.index(target) + 1]))
                self.assertEqual(self.state_file.read_bytes(), original)
                self.assertEqual([p.read_bytes() for p in self.files()], [b"Kept"])
                self.assertFalse(list(directory.glob(".*.tmp")))

        self.upload(b"Accepted")
        self.assertCountEqual([p.read_bytes() for p in self.files()], [b"Kept", b"Accepted"])

    def test_conflicting_upload_reclaims_only_its_own_bytes(self) -> None:
        for fast in (True, False):
            with self.subTest(fast=fast):
                accepted = self.upload(b"Existing bytes")
                peer = self.peer()
                save_bundle = self.service._save_bundle
                peer_attachment = None
                peer_state = None

                def save_after_peer(bundle: dict[str, object], **kwargs: object) -> None:
                    nonlocal peer_attachment, peer_state
                    peer_attachment = self.upload(b"Peer bytes", service=peer)["attachment"]
                    peer_state = self.state_file.read_bytes()
                    return save_bundle(bundle, **kwargs)

                with (
                    patch(
                        "minimal_kanban.services.card_service.get_fast_state_writes_enabled",
                        return_value=fast,
                    ),
                    patch.object(self.service, "_save_bundle", side_effect=save_after_peer),
                    self.assertRaises(ServiceError) as caught,
                ):
                    self.upload(b"Rejected bytes")

                self.assertEqual(caught.exception.code, "state_write_conflict")
                self.assertEqual(self.state_file.read_bytes(), peer_state)
                reopened = self.peer()
                active = reopened.list_card_attachments({"card_id": self.card_id})["attachments"]
                self.assertEqual(len(self.files()), len(active))
                self.assertNotIn(b"Rejected bytes", [path.read_bytes() for path in self.files()])
                for attachment, content in (
                    (accepted["attachment"], b"Existing bytes"),
                    (peer_attachment, b"Peer bytes"),
                ):
                    path, _ = reopened.get_attachment_download(self.card_id, attachment["id"])
                    self.assertEqual(path.read_bytes(), content)

    def test_cleanup_failure_keeps_original_conflict(self) -> None:
        save_bundle = self.service._save_bundle

        def conflict(bundle: dict[str, object], **kwargs: object) -> None:
            self.peer().create_card({"title": "Peer mutation", "deadline": {"hours": 2}})
            return save_bundle(bundle, **kwargs)

        with (
            patch.object(self.service, "_save_bundle", side_effect=conflict),
            patch.object(
                self.service, "_delete_attachment_file", side_effect=OSError("busy")
            ) as delete,
            patch.object(self.logger, "warning") as warning,
            self.assertRaises(ServiceError) as caught,
        ):
            self.upload()

        self.assertEqual(caught.exception.code, "state_write_conflict")
        self.assertEqual(
            self.peer().list_card_attachments({"card_id": self.card_id})["attachments"], []
        )
        self.assertEqual(len(self.files()), 1)
        delete.assert_called_once()
        self.assertTrue(
            any(
                call.args[0] == "attachment upload cleanup deferred card_id=%s attachment_id=%s"
                for call in warning.call_args_list
            )
        )

    def test_late_save_error_preserves_committed_attachment_bytes(self) -> None:
        save_bundle = self.service._save_bundle

        def committed_then_failed(bundle: dict[str, object], **kwargs: object) -> None:
            save_bundle(bundle, **kwargs)
            raise OSError("Late response failure")

        with (
            patch.object(self.service, "_save_bundle", side_effect=committed_then_failed),
            self.assertRaisesRegex(OSError, "Late response failure"),
        ):
            self.upload()

        reopened = self.peer()
        attachments = reopened.list_card_attachments({"card_id": self.card_id})["attachments"]
        self.assertEqual(len(attachments), 1)
        path, _ = reopened.get_attachment_download(self.card_id, attachments[0]["id"])
        self.assertEqual(path.read_bytes(), b"Synthetic attachment")

    def test_attachment_preview_uses_one_file_snapshot_while_removal_proceeds(self) -> None:
        attachment_id = self.upload()["attachment"]["id"]
        query = {"card_id": self.card_id, "attachment_id": attachment_id}
        entered, resume = Event(), Event()
        extract = self.service._attachment_content_payload

        def paused_extraction(**kwargs):
            entered.set()
            self.assertTrue(resume.wait(10), "Synthetic extraction was not released")
            return extract(**kwargs)

        with (
            patch.object(
                self.service, "_attachment_content_payload", side_effect=paused_extraction
            ),
            patch.object(
                self.service,
                "_read_attachment_file_bytes",
                wraps=self.service._read_attachment_file_bytes,
            ) as read_file,
            ThreadPoolExecutor(max_workers=2) as workers,
        ):
            preview = workers.submit(self.service.read_card_attachment, query)
            try:
                self.assertTrue(entered.wait(5), "Attachment extraction not entered")
                workers.submit(self.service.remove_card_attachment, query).result(5)
            finally:
                resume.set()
            captured = preview.result(5)
        self.assertEqual(captured["content"]["text"], "Synthetic attachment")
        self.assertEqual(captured["attachment"]["sha256"], captured["content"]["sha256"])
        self.assertFalse(captured["attachment"]["removed"])
        self.assertTrue(captured["attachment"]["exists_on_disk"])
        self.assertEqual([item["id"] for item in captured["card"]["attachments"]], [attachment_id])
        read_file.assert_called_once()
        self.assertEqual(self.files(), [])
        with self.assertRaises(ServiceError) as removed:
            self.service.read_card_attachment(query)
        self.assertEqual(removed.exception.code, "not_found")

    def test_utf16_bom_text_is_decoded_before_single_byte_fallback(self) -> None:
        text = "Заказ 123 — готов\nПроверка текста"
        for encoding, bom in (("utf-16-le", b"\xff\xfe"), ("utf-16-be", b"\xfe\xff")):
            with self.subTest(encoding=encoding):
                content = bom + text.encode(encoding)
                added = self.upload(content)
                result = self.service.read_card_attachment(
                    {"card_id": self.card_id, "attachment_id": added["attachment"]["id"]}
                )["content"]
                self.assertEqual(result["text"], text)
                self.assertEqual(result["encoding"], "utf-16")
                self.assertEqual(result["text_length"], len(text))
                path, _ = self.service.get_attachment_download(
                    self.card_id, added["attachment"]["id"]
                )
                self.assertEqual(path.read_bytes(), content)

    def test_legacy_text_encodings_keep_their_content(self) -> None:
        text = "Заказ 123 готов\nПроверка текста"
        for encoding in ("utf-8", "utf-8-sig", "cp1251"):
            with self.subTest(encoding=encoding):
                added = self.upload(text.encode(encoding))
                content = self.service.read_card_attachment(
                    {"card_id": self.card_id, "attachment_id": added["attachment"]["id"]}
                )["content"]
                self.assertEqual(content["text"], text)

    def test_utf16_character_crossing_detection_sample_boundary_is_accepted(self) -> None:
        text = "a" * 4094 + "\U0001f697" + " End"
        for encoding, bom in (("utf-16-le", b"\xff\xfe"), ("utf-16-be", b"\xfe\xff")):
            with self.subTest(encoding=encoding):
                added = self.upload(bom + text.encode(encoding))
                content = self.service.read_card_attachment(
                    {
                        "card_id": self.card_id,
                        "attachment_id": added["attachment"]["id"],
                        "max_chars": 5000,
                    }
                )["content"]
                self.assertEqual(content["text"], text)
