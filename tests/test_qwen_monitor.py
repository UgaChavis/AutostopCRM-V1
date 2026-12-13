"""Exercise the host observer without touching the worker or production output."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

if sys.platform == "linux":
    import fcntl

    from scripts import qwen_monitor as monitor


@unittest.skipUnless(sys.platform == "linux", "MNG1 uses Linux flock")
class QwenMonitorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.now = 1797151249
        self.job = {"id": "123456789a", "time": self.now - 30, "prompt": "PRIVATE"}
        self.info = {
            "model": "qwen4-35b-a3b-uncensored-q6",
            "loaded": True,
            "context": {"max_positions": 147456},
            "activity": {"in_flight": 0},
            "machine": {
                "at": self.now,
                "gpu": {"util_pct": 12, "used_mib": 100, "total_mib": 200, "name": "PRIVATE"},
            },
        }

    def sample(self):
        return monitor.snapshot(self.root, self.info, self.now)

    def test_active_slot_not_stale_current_file(self):
        (self.root / "current").write_text(json.dumps(self.job))
        with (self.root / "slot").open("w") as handle:
            self.assertIsNone(self.sample()["current"])
            fcntl.flock(handle, fcntl.LOCK_EX)
            data = self.sample()
            self.assertEqual(data["state"], "running")
            self.assertEqual(data["current"], {"id": self.job["id"], "seconds": 30})
        self.assertEqual(self.sample()["state"], "ready")
        self.assertEqual(data["gpu"]["util_pct"], 12)
        self.assertNotIn("PRIVATE", json.dumps(data))

    def test_health_and_flags(self):
        self.info["activity"]["in_flight"] = 1
        self.info["machine"]["at"] -= 15
        self.assertEqual(self.sample()["state"], "busy")
        self.assertIsNone(self.sample()["gpu"])
        self.info = None
        self.assertEqual(self.sample()["state"], "offline")
        (self.root / "retry").write_text(str(self.now + 10))
        self.assertEqual(self.sample()["state"], "cooldown")
        (self.root / "disabled").touch()
        self.assertEqual(self.sample()["state"], "disabled")

    def test_history_counts_and_atomic_snapshot(self):
        midnight = int(monitor.datetime(2026, 12, 13, tzinfo=monitor.ZONE).timestamp())
        row = dict(self.job, status="completed", seconds=10)
        rows = [
            dict(row, time=midnight - 20),
            dict(row, time=midnight - 5),
            dict(row, status="failed"),
            dict(row, status="PRIVATE"),
            dict(row, id="PRIVATE"),
            None,
        ] + [dict(row, status="busy")] * 21
        (self.root / "history.json").write_text(json.dumps(rows))
        path = self.root / "qwen.json"
        monitor.publish(path, self.sample())
        data = json.loads(path.read_text())
        self.assertEqual((data["completed"], data["errors"]), (1, 1))
        self.assertEqual(len(data["history"]), 20)
        self.assertNotIn("PRIVATE", path.read_text())
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        (self.root / "history.json").write_text("[")
        monitor.publish(path, self.sample())
        self.assertEqual(json.loads(path.read_text())["history"], [])
