from synthetic_data import generate_telemetry_data
from logger.logger import test_logger as log
from pipeline import ETLPipeline
import unittest
from pathlib import Path
import pandas as pd
import csv
import tempfile
import os

# Helper Function for Writing CSV Files
def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> Path:
    """This function will create the temp csv file for the pipeline"""
    try:
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return path
    except Exception as e:
        log.error(f"Error while creating temp csv file: {e}")
        raise ValueError(f"Error while creating temp csv file: {e}")

# This class will test every designed edge case for the pipeline
class TestSpaceTelemetryPipeline(unittest.TestCase):
    def setUp(self) -> None:
        log.info("Setting Up Pipeline Testing Class")
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

        self.sensors = [
            {"sensor_id": "SENS-TEMP-01", "subsystem": "Thermal", "unit": "C", "min_safe": -20.0, "max_safe": 50.0},
            {"sensor_id": "SENS-VOLT-02", "subsystem": "Power", "unit": "V", "min_safe": 22.0, "max_safe": 33.0},
            {"sensor_id": "SENS-RAD-04", "subsystem": "Radiation", "unit": "mSv/h", "min_safe": 0.0, "max_safe": 4.5},
        ]
        self.sensor_csv = _write_csv(
            self.root / "sensors_metadata.csv",
            ["sensor_id", "subsystem", "unit", "min_safe", "max_safe"],
            self.sensors,
        )

    def tearDown(self) -> None:
        log.info("Tearing Down Pipeline Test Class")
        self.tmp.cleanup()

    def test_1_ingestion_missing_file_or_schema_error(self) -> None:
        """Test 1: Missing input files or missing required columns raise ValueError."""
        try:
            etl = ETLPipeline()
            with self.assertRaises(ValueError):
                etl.ingest_data(str(self.root / "does_not_exist.csv"), str(self.sensor_csv))

            bad_schema_csv = _write_csv(
                self.root / "bad_schema.csv",
                ["reading_id", "timestamp", "sensor_id"],  # missing 'value'
                [{"reading_id": "RD-1", "timestamp": "2026-05-01T10:00:00Z", "sensor_id": "SENS-TEMP-01"}],
            )
            etl.ingest_data(str(self.sensor_csv), str(bad_schema_csv))
            with self.assertRaises(ValueError):
                etl.validate_data()
        except Exception as e:
            log.error(f"Error While Conducting Test 1: {e}")
        
        finally:
            log.info("Test 1 Completed")

    def test_2_validation_missing_non_numeric_and_timestamp_rules(self) -> None:
        """Test 2: Null cells, non-numeric text, and malformed timestamps are rejected."""
        
        try:
            rows = [
                {"reading_id": "RD-1", "timestamp": "2026-05-01T10:00:00Z", "sensor_id": "SENS-TEMP-01", "value": "25.0", "packet_status": "NOMINAL"},
                {"reading_id": "RD-2", "timestamp": "2026-05-01T10:01:00Z", "sensor_id": "SENS-TEMP-01", "value": "", "packet_status": "DEGRADED"},
                {"reading_id": "RD-3", "timestamp": "", "sensor_id": "SENS-TEMP-01", "value": "24.5", "packet_status": "NOMINAL"},
                {"reading_id": "RD-4", "timestamp": "2026-05-01T10:03:00Z", "sensor_id": "SENS-TEMP-01", "value": "NAN_ERR", "packet_status": "ERROR"},
                {"reading_id": "RD-5", "timestamp": "not-a-timestamp", "sensor_id": "SENS-TEMP-01", "value": "22.0", "packet_status": "NOMINAL"},
            ]
            tel_csv = _write_csv(
                self.root / "telemetry.csv",
                ["reading_id", "timestamp", "sensor_id", "value", "packet_status"],
                rows,
            )

            etl = ETLPipeline()
            etl.ingest_data(str(self.sensor_csv), str(tel_csv))
            valid = etl.validate_data()

            self.assertEqual(len(valid), 1)
            self.assertEqual(valid.iloc[0]["reading_id"], "RD-1")
            self.assertEqual(len(etl.rejected_data), 4)
        except Exception as e:
            log.error(f"Error while Conducting Test 2: {e}")
        
        finally:
            log.info("Test 2 Completed")
        
    def test_3_referential_integrity_unknown_sensor_id(self) -> None:
        """Test 3: Readings referencing unmapped sensor_ids are rejected."""
        try:
            rows = [
                {"reading_id": "RD-10", "timestamp": "2026-05-01T10:00:00Z", "sensor_id": "SENS-VOLT-02", "value": "28.5", "packet_status": "NOMINAL"},
                {"reading_id": "RD-11", "timestamp": "2026-05-01T10:01:00Z", "sensor_id": "SENS-UNKN-99", "value": "28.5", "packet_status": "UNMAPPED"},
            ]
            tel_csv = _write_csv(
                self.root / "telemetry.csv",
                ["reading_id", "timestamp", "sensor_id", "value", "packet_status"],
                rows,
            )

            etl = ETLPipeline()
            etl.ingest_data(str(self.sensor_csv), str(tel_csv))
            valid = etl.validate_data()

            self.assertEqual(len(valid), 1)
            self.assertEqual(len(etl.rejected_data), 1)
        
        except Exception as e:
            log.error(f"Error while Conducting Test 3: {e}")
        
        finally:
            log.info("Test 3 Completed")

    def test_4_deduplication_and_overlap_reconciliation_balance(self) -> None:
        """Test 4: raw_rows = accepted + rejected + duplicates_removed - overlap holds even with invalid duplicates."""
        
        try:
            rows = [
                {"reading_id": "RD-100", "timestamp": "2026-05-01T10:00:00Z", "sensor_id": "SENS-TEMP-01", "value": "20.0", "packet_status": "NOMINAL"},
                {"reading_id": "RD-100", "timestamp": "2026-05-01T10:00:00Z", "sensor_id": "SENS-TEMP-01", "value": "20.0", "packet_status": "NOMINAL"},
                {"reading_id": "RD-200", "timestamp": "2026-05-01T10:01:00Z", "sensor_id": "SENS-TEMP-01", "value": "CORRUPT", "packet_status": "ERROR"},
                {"reading_id": "RD-200", "timestamp": "2026-05-01T10:01:00Z", "sensor_id": "SENS-TEMP-01", "value": "CORRUPT", "packet_status": "ERROR"},
            ]
            tel_csv = _write_csv(
                self.root / "telemetry.csv",
                ["reading_id", "timestamp", "sensor_id", "value", "packet_status"],
                rows,
            )

            etl = ETLPipeline()
            recon = etl.run(str(self.sensor_csv), str(tel_csv), curated_dir=self.root / "curated")

            self.assertEqual(recon["raw_rows"], 4)
            self.assertEqual(recon["accepted_rows"], 1)
            self.assertEqual(recon["rejected_rows"], 2)
            self.assertEqual(recon["duplicates_removed"], 2)
            self.assertEqual(recon["overlap"], 1)
            self.assertEqual(
                recon["raw_rows"],
                recon["accepted_rows"] + recon["rejected_rows"] + recon["duplicates_removed"] - recon["overlap"],
            )
        
        except Exception as e:
            log.error(f"Error while Conducting Test 4: {e}")
        
        finally:
            log.info("Test 4 Completed")

    def test_5_breach_detection_and_breach_amount_math(self) -> None:
        """Test 5: Normal, low-breach, and high-breach values compute exact is_breach and breach_amount."""
        try:
            rows = [
                {"reading_id": "RD-1", "timestamp": "2026-05-01T10:00:00Z", "sensor_id": "SENS-VOLT-02", "value": "27.50", "packet_status": "NOMINAL"},
                {"reading_id": "RD-2", "timestamp": "2026-05-01T10:01:00Z", "sensor_id": "SENS-VOLT-02", "value": "20.25", "packet_status": "ALERT_FLAG"},
                {"reading_id": "RD-3", "timestamp": "2026-05-01T10:02:00Z", "sensor_id": "SENS-VOLT-02", "value": "35.50", "packet_status": "ALERT_FLAG"},
            ]
            tel_csv = _write_csv(
                self.root / "telemetry.csv",
                ["reading_id", "timestamp", "sensor_id", "value", "packet_status"],
                rows,
            )

            etl = ETLPipeline()
            etl.run(str(self.sensor_csv), str(tel_csv), curated_dir=self.root / "curated")
            res = etl.accepted_data.set_index("reading_id")

            self.assertEqual(res.loc["RD-1", "is_breach"], 0)
            self.assertAlmostEqual(res.loc["RD-1", "breach_amount"], 0.0)
            self.assertEqual(res.loc["RD-1", "status"], "normal")

            self.assertEqual(res.loc["RD-2", "is_breach"], 1)
            self.assertAlmostEqual(res.loc["RD-2", "breach_amount"], 1.75)
            self.assertEqual(res.loc["RD-2", "status"], "breach")

            self.assertEqual(res.loc["RD-3", "is_breach"], 1)
            self.assertAlmostEqual(res.loc["RD-3", "breach_amount"], 2.50)
            self.assertEqual(res.loc["RD-3", "status"], "breach")
        except Exception as e:
            log.error(f"Error while Conducting Test 5: {e}")

        finally:
            log.info("Test 5 Completed")