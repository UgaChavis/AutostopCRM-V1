from __future__ import annotations

import math
import sys
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from minimal_kanban.performance import (  # noqa: E402
    MeasuredRLock,
    RequestPerformanceTrace,
    record_timing,
    request_performance_trace,
)
from minimal_kanban.storage.file_lock import ProcessFileLock  # noqa: E402


class ProcessFileLockTimingTests(unittest.TestCase):
    def test_timeout_records_one_wait_and_propagates(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "state.lock"
            probe = ProcessFileLock(path, timeout_seconds=0, metric_name="file_lock")
            with ProcessFileLock(path).acquire(), request_performance_trace() as trace:
                with patch("minimal_kanban.performance.perf_counter", side_effect=[1.0, 1.025]):
                    with self.assertRaises(TimeoutError), probe.acquire(existing_only=True):
                        self.fail("Entered a locked section")

                self.assertEqual(trace.counts, {"file_lock": 1})
                self.assertAlmostEqual(trace.durations_ms["file_lock"], 25.0)
                timings = trace.server_timing(app_duration_ms=30).split(", ")
                self.assertIn("lock;dur=25.0", timings)
                self.assertIn("file_lock;dur=25.0", timings)
                self.assertIn("file_lock_ms=25.0", trace.log_fields(app_duration_ms=30))

    def test_body_error_is_not_a_second_wait_and_releases_the_file(self) -> None:
        with TemporaryDirectory() as directory, request_performance_trace() as trace:
            path = Path(directory) / "state.lock"
            probe = ProcessFileLock(path, timeout_seconds=0, metric_name="file_lock")
            with self.assertRaisesRegex(TimeoutError, "body"), probe.acquire():
                self.assertEqual(trace.counts["file_lock"], 1)
                raise TimeoutError("body")
            self.assertEqual(trace.counts, {"file_lock": 1})
            with probe.acquire(existing_only=True):
                self.assertEqual(trace.counts["file_lock"], 2)

    def test_missing_file_and_untracked_lock_do_not_add_metrics(self) -> None:
        with TemporaryDirectory() as directory, request_performance_trace() as trace:
            path = Path(directory) / "state.lock"
            probe = ProcessFileLock(path, metric_name="file_lock")
            with self.assertRaises(FileNotFoundError), probe.acquire(existing_only=True):
                self.fail("Created a missing file")
            with ProcessFileLock(path).acquire():
                self.assertFalse(trace.counts)
                self.assertFalse(trace.durations_ms)


class RequestPerformanceTraceTests(unittest.TestCase):
    def test_log_fields_normalize_non_finite_and_negative_app_duration(self) -> None:
        trace = RequestPerformanceTrace()

        for duration in (math.nan, -2.5):
            with self.subTest(duration=duration):
                fields = trace.log_fields(app_duration_ms=duration)
                self.assertEqual(fields.split()[0], "total_ms=0.0")

    def test_server_timing_contains_complete_finite_contract(self) -> None:
        trace = RequestPerformanceTrace()
        trace.add("service_lock", 1.25)
        trace.add("service_lock_hold", 4.25)
        trace.add("store_lock", 2.5)
        trace.add("file_lock", 3.75)
        trace.add("client_search_lock", 0.5)
        trace.add("client_search_lock_hold", 1.6)
        trace.add("client_search_snapshot", 2.4)
        trace.add("client_search_rank", 1.3)
        trace.add("client_search_serialize", 0.8)
        trace.add("audit_archive", 4.0)
        trace.add("repair_order_text", 5.0)
        trace.add("runtime_cleanup", 6.0)
        trace.add("normalize", 7.0)
        trace.add("serialize", 8.0)
        trace.add("change_feed_prepare", 9.0)
        trace.add("write", 10.0)
        trace.add("change_feed_commit", 11.0)
        trace.add("storage", 12.0)
        trace.add("serialize", math.nan)
        trace.add("write", math.inf)

        header = trace.server_timing(app_duration_ms=20.0)

        expected_names = {
            "app",
            "total",
            "lock",
            "service_lock",
            "service_lock_hold",
            "store_lock",
            "file_lock",
            "client_search_lock",
            "client_search_lock_hold",
            "client_search_snapshot",
            "client_search_rank",
            "client_search_serialize",
            "audit_archive",
            "repair_order_text",
            "runtime_cleanup",
            "normalize",
            "serialize",
            "change_feed_prepare",
            "write",
            "change_feed_commit",
            "storage",
            "board_wait",
        }
        parsed = {
            part.split(";", 1)[0]: float(part.split("=", 1)[1]) for part in header.split(", ")
        }
        self.assertEqual(set(parsed), expected_names)
        self.assertAlmostEqual(parsed["lock"], 8.0)
        self.assertAlmostEqual(parsed["client_search_lock_hold"], 1.6)
        self.assertAlmostEqual(parsed["client_search_snapshot"], 2.4)
        self.assertAlmostEqual(parsed["client_search_rank"], 1.3)
        self.assertAlmostEqual(parsed["client_search_serialize"], 0.8)
        self.assertAlmostEqual(parsed["service_lock_hold"], 4.2)
        self.assertTrue(all(math.isfinite(value) and value >= 0 for value in parsed.values()))

    def test_context_resets_after_success_and_exception(self) -> None:
        with request_performance_trace() as first:
            record_timing("normalize", 3.0)
        record_timing("normalize", 100.0)
        self.assertEqual(first.durations_ms["normalize"], 3.0)

        with (
            self.assertRaisesRegex(RuntimeError, "boom"),
            request_performance_trace() as second,
        ):
            record_timing("write", 4.0)
            raise RuntimeError("boom")
        record_timing("write", 100.0)
        self.assertEqual(second.durations_ms["write"], 4.0)

    def test_parallel_threads_do_not_share_metrics(self) -> None:
        barrier = threading.Barrier(2)
        results: list[float] = []

        def worker(value: float) -> None:
            with request_performance_trace() as trace:
                barrier.wait()
                record_timing("storage", value)
                barrier.wait()
                results.append(trace.durations_ms["storage"])

        threads = [
            threading.Thread(target=worker, args=(11.0,)),
            threading.Thread(target=worker, args=(22.0,)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(sorted(results), [11.0, 22.0])

    def test_reentrant_lock_records_one_outermost_hold(self) -> None:
        lock = MeasuredRLock("service_lock")
        with request_performance_trace() as trace:
            with lock:
                with lock:
                    self.assertNotIn("service_lock_hold", trace.durations_ms)
                self.assertNotIn("service_lock_hold", trace.durations_ms)
            self.assertEqual(trace.counts["service_lock_hold"], 1)
            self.assertGreaterEqual(trace.durations_ms["service_lock_hold"], 0)
            self.assertEqual(trace.counts["service_lock"], 2)

    def test_failed_nonblocking_acquire_does_not_record_hold(self) -> None:
        lock = MeasuredRLock("service_lock")
        entered = threading.Event()
        release = threading.Event()

        def holder() -> None:
            with lock:
                entered.set()
                release.wait(timeout=5)

        worker = threading.Thread(target=holder)
        worker.start()
        try:
            self.assertTrue(entered.wait(timeout=5))
            with request_performance_trace() as trace:
                self.assertFalse(lock.acquire(blocking=False))
                self.assertEqual(trace.counts["service_lock"], 1)
                self.assertNotIn("service_lock_hold", trace.durations_ms)
        finally:
            release.set()
            worker.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
