from collections import Counter
import csv
from datetime import datetime
from pathlib import Path
import tempfile
import time
from unittest import TestCase
import unittest

from logger.logger import test_logger as log

# Update this import if your generator function lives in another module
from synthetic_data import generate_telemetry_data


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _is_valid_float(val: str) -> bool:
    try:
        num = float(val)
        return num == num and abs(num) != float("inf")
    except (ValueError, TypeError):
        return False


class TestsGeneratedTelemetryStandalone(TestCase):
    """Standalone test class verifying generated telemetry outputs, distributions, and timing."""

    def setUp(self) -> None:
        """Set up temporary directory for isolated generator runs."""
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        """Clean up temporary directory after each test."""
        self.tmp.cleanup()

    def test_seeded_generation_bounds_and_breaches(self) -> None:
        """Verify seeded output schema, valid sensor bounds, and injected breach counts."""
        try:
            log.info("Testing Seeded Telemetry Generation and Bounds")

            meta_path, tel_path, stats = generate_telemetry_data(
                raw_dir=self.root / "raw_seeded", num_readings=400, seed=42
            )

            self.assertTrue(meta_path.is_file())
            self.assertTrue(tel_path.is_file())

            sensors = _read_csv_rows(meta_path)
            readings = _read_csv_rows(tel_path)

            self.assertEqual(len(sensors), 4)
            self.assertEqual(len(readings), stats["total_rows"])
            self.assertGreaterEqual(len(readings), 400)

            bounds_by_id: dict[str, tuple[float, float]] = {}
            for s in sensors:
                low = float(s["min_safe"])
                high = float(s["max_safe"])
                self.assertLess(low, high)
                bounds_by_id[s["sensor_id"]] = (low, high)

            known_breaches = 0
            for r in readings:
                sid = r["sensor_id"]
                if sid in bounds_by_id and r["timestamp"] and _is_valid_float(r["value"]):
                    low, high = bounds_by_id[sid]
                    val = float(r["value"])
                    if val >= 0.0 and (val < low or val > high):
                        known_breaches += 1

            self.assertEqual(known_breaches, stats["injected_breaches"])
            log.info(
                "Seeded generation verified: raw_rows=%d, injected_breaches=%d",
                len(readings),
                known_breaches,
            )

        except Exception as e:
            log.error(f"Seeded Generation Test Error: {e}")
            raise RuntimeError(f"Seeded Generation Test Error: {e}")

        finally:
            log.info("Seeded Generation Test Complete")

    def test_seed_reproducibility_and_hourly_buckets(self) -> None:
        """Verify identical seeds reproduce identical files and timestamps bucket cleanly by UTC hour."""
        try:
            log.info("Testing Seed Reproducibility and Hourly Bucket Aggregation")

            meta_a, tel_a, stats_a = generate_telemetry_data(
                raw_dir=self.root / "run_a", num_readings=250, seed=101
            )
            meta_b, tel_b, stats_b = generate_telemetry_data(
                raw_dir=self.root / "run_b", num_readings=250, seed=101
            )

            self.assertEqual(stats_a, stats_b)
            self.assertEqual(_read_csv_rows(meta_a), _read_csv_rows(meta_b))
            self.assertEqual(_read_csv_rows(tel_a), _read_csv_rows(tel_b))

            rows = _read_csv_rows(tel_a)
            hour_status_counts: Counter[tuple[str, str]] = Counter()
            valid_ts_count = 0

            for r in rows:
                ts_str = r["timestamp"].strip()
                if not ts_str:
                    continue
                parsed = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                hour_bucket = parsed.strftime("%Y-%m-%dT%H:00Z")
                hour_status_counts[(hour_bucket, r["packet_status"])] += 1
                valid_ts_count += 1

            self.assertGreater(valid_ts_count, 0)
            self.assertEqual(sum(hour_status_counts.values()), valid_ts_count)
            log.info(
                "Reproducibility and hourly bucketing verified across %d timestamped rows and %d buckets",
                valid_ts_count,
                len(hour_status_counts),
            )

        except Exception as e:
            log.error(f"Reproducibility and Hourly Bucket Test Error: {e}")
            raise RuntimeError(f"Reproducibility and Hourly Bucket Test Error: {e}")

        finally:
            log.info("Reproducibility and Hourly Bucket Test Complete")

    def test_generation_timing_comparison(self) -> None:
        """Compare generator runtime across 100, 400, and 2000 base readings using the same seed."""
        try:
            log.info("Testing Generator Timing Comparison Across Dataset Sizes")

            sizes = (100, 400, 2000)
            durations: dict[int, float] = {}
            row_counts: dict[int, int] = {}

            for n in sizes:
                t0 = time.perf_counter()
                _, tel_path, stats = generate_telemetry_data(
                    raw_dir=self.root / f"bench_{n}", num_readings=n, seed=42
                )
                elapsed = time.perf_counter() - t0

                durations[n] = elapsed
                row_counts[n] = len(_read_csv_rows(tel_path))
                self.assertEqual(row_counts[n], stats["total_rows"])
                self.assertGreater(elapsed, 0.0)
                self.assertLess(elapsed, 10.0)
                log.info(
                    "Batch size=%d -> total_rows=%d, elapsed=%.5fs",
                    n,
                    row_counts[n],
                    elapsed,
                )

            self.assertLess(durations[100], durations[2000])

        except Exception as e:
            log.error(f"Generator Timing Comparison Error: {e}")
            raise RuntimeError(f"Generator Timing Comparison Error: {e}")

        finally:
            log.info("Generator Timing Comparison Complete")


if __name__ == "__main__":
    unittest.main(verbosity=2)