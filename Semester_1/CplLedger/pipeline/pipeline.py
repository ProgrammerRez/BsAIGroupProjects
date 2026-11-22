"""
This file is suppossed to encompass the whole working pipeline with the following steps:

1. Ingest - Take and Load the data and keep it in raw counts

2. Validate - Now this has three steps:
    - No Null Values and all values are suppossed to be proper types
    - Should be a valid timestamp and non negative stuff where applicable
    - Sensor Exists and Metadata bounds are valid

3. Transform - Now this has more steps:
    - Deduplicate Data Rows on reading_id. Compute invalid and duplicate rows and balance using this equation: 
    `(raw_rows = accepted_rows + rejected_rows + duplicates_removed - overlap)`
    - Join Dedpulicated Data, with sensor data and compute `is breach` and breach amount and seperate `normal` vs `breach` status.

4. Store - Write the clean data to a sqlite db
"""

from logging import error
from logger.logger import pipeline_logger as log
from pathlib import Path
import pandas as pd
import numpy as np
import sqlite3
import os


# Filenames for the data
SENSOR_DATA = "sensors_metadata.csv"
TELEMETRY_DATA = "telemetry_readings.csv"
NON_NEGATIVE_SUBSYSTEMS = {"Power", "Radiation"}

class ETLPipeline:

    def __init__(self) -> None:
        
        # Data Ingestion Variables
        self.sensor_df: pd.DataFrame | None = None
        self.telemetry_df: pd.DataFrame | None = None

        # Sorted Variables after Validation
        self.valid_data: pd.DataFrame | None = None
        self.rejected_data: pd.DataFrame = pd.DataFrame()


    def ingest_data(self, path: str | Path) -> tuple[pd.DataFrame, pd.DataFrame]:
        """This function will ingest the provided synthetic data from provided path""" 
        try:

            # Creating Paths
            base_path = Path(path)
            sensor_path = Path(path + SENSOR_DATA)
            telemetry_path = Path(path + TELEMETRY_DATA)

            # First Verifying if Path Exists
            if not base_path.exists() or not base_path.is_dir():
                log.error("INGESTION ERROR: Path doesn't exist")
                raise FileNotFoundError("INGESTION ERROR: Path doesn't exist")
            
            if not sensor_path.exists() or not telemetry_path.is_dir():
                log.error("INGESTION ERROR: File Paths don't exist")
                raise FileNotFoundError("INGESTION ERROR: File Paths don't exist")
            

            # Then loading the data
            self.sensor_df = pd.read_csv(sensor_path)
            self.telemetery_df = pd.read_csv(telemetry_path)

            log.info("Ingested %d telemetry and %d sensor rows of data",
                    len(self.telemetery_df),
                    len(self.sensor_df))

        except Exception as e:
            log.error(f"INGESTION ERROR: {e}")
            raise ValueError(f"INGESTION ERROR: {e}")

    def _append_rejected_rows(self, df: pd.DataFrame, reason: str):
        """This function would add the rejected dataframe to the rejected data"""
        try:
            log.info("Adding Dataframe to Rejected Data")

            # Return if df is empty
            if df.empty:
                log.warning("Dataframe is Empty")
                return
            
            # If df isn't empty
            df["rejected_reason"] = reason
            self.rejected_data = pd.concat([self.rejected_data, df], axis=0, ignore_index=True)
            return

        except Exception as e:
            log.error(f"Rejected Data Appending Error: {e}")
            raise ValueError(f"Rejected Data Appending Error: {e}")

    def validate_data(self) -> None:
        """This function validates the data based on the rules"""

        try:
            if self.telemetry_df is None or self.sensor_df is None:
                raise RuntimeError("Data Ingestion Has Not Occurred")

            log.info("Validating Data....")
            
            df = self.telemetry_df.copy()
            self.rejected_data = pd.DataFrame()
            df["_raw_idx"] = df.index

            # Validating Sensor Metadata Bounds First
            sensors = self.sensor_df.copy()
            sensors["sensor_id"] = sensors["sensor_id"].astype(str).str.strip()
            sensors["min_safe"] = pd.to_numeric(sensors["min_safe"], errors="coerce")
            sensors["max_safe"] = pd.to_numeric(sensors["max_safe"], errors="coerce")
            
            # Filtering Valid Sensors from the Data
            valid_sensors = sensors.dropna(subset=["sensor_id", "min_safe", "max_safe"])
            valid_sensors = valid_sensors[valid_sensors["min_safe"] < valid_sensors["max_safe"]]

            # Creating Sensor Lookup
            sensor_lookup = valid_sensors.set_index("sensor_id").to_dict(orient="index")

            # Checking if required_columns are not missing
            log.info("Verifying Na Values in Required Columns")
            required_cols = ["reading_id", "timestamp", "sensor_id", "value"]
            has_missing = pd.Series(False, index=df.index)

            for col in required_cols:
                if col not in df.columns:
                    log.warning(f"Column: {col} not found in df")
                    raise ValueError(f"Column: {col} not found in df")
                
                has_missing = has_missing | df[col].isna() | (df[col].str.strip() == "")

            # Appending Missing Values to Rejected Data
            self._append_rejected_rows(df[has_missing], "R1_MISSING_CELL_VALUES")
            df = df[~has_missing].copy()

            log.info("Validating Data Types in Required Columns")

            # Parse Numeric Value
            df["numeric_values"] = pd.to_numeric(df["value"].str.strip(), errors="coerce")
            bad_values = df["numeric_values"].isna() | (~np.isfinite(df["numeric_value"]))
            self._append_rejected_rows(df[bad_values], reason="R1_INVALID_NUMERIC_VALUE")
            df = df[~bad_values].copy()


            # Parse Datatime TimeStamp
            df["parsed_timestamp"] = pd.to_datetime(df["timestamp"].str.strip(), format="ISO8601", utc=True, errors="coerce")
            bad_ts = df["parsed_timestamp"].isna()
            self._append_rejected_rows(bad_ts, "R2_INVALID_TIMESTAMP_VALUE")
            df = df[~bad_ts].copy()

            # Checking Sensor ID's and Value Checks

            df["clean_sensor_id"] = df["sensor_id"].str.strip()
            invalid_row_mask = pd.Series(False, index=df.index)
            rejection_reasons: dict[int, str] = {}

            # Iterating Over the Rows
            for i, row in df.iterrows():
                sid = row["clean_sensor_id"]
                
                # Verifying Sensor ID
                if sid not in sensor_lookup:
                    invalid_row_mask.loc[i] = True
                    rejection_reasons[i] = "R3_INVALID_SENSOR_ID"
                    continue
            
                # Verifying Subsystem Value Range
                meta = sensor_lookup[sid]
                sybsystem = str(meta.get("subsystem", ""))
                val = float(row["numeric_values"])

                if sybsystem not in NON_NEGATIVE_SUBSYSTEMS and val < 0.0:
                    invalid_row_mask.loc[i] = True
                    rejection_reasons[i] = "R3_INVALID_VALUE_RANGE_BASED_ON_SENSOR"

            # Adding to Rejected Data
            if invalid_row_mask.any():
                failed_sensor_val_test = df[invalid_row_mask].copy()
                failed_sensor_val_test["rejection_reasons"] = failed_sensor_val_test.index.map(rejection_reasons)
                self.rejected_data = pd.concat([self.rejected_data, failed_sensor_val_test], axis=0, ignore_index=True)

            # Seperating Rejected Data
            self.valid_data = df[~invalid_row_mask].copy()
            
            # Logging Final Result
            log.info(
            "Validation complete: %d rows passed validation, %d failed rows recorded",
            len(self.valid_df),
            len(self.rejected_data),
                )

            # Returning Final Result
            return self.valid_df

        except Exception as e:
            log.error(f"Validation Error: {e}")
            raise ValueError(f"Validation Error: {e}")


    def trasnform_data(self):
        """This function does the transformation step"""
        try:
            log.info("Transforming Data")

            # First Checking for Previous Steps
            if not self.telemetry_df or not self.sensor_df or not self.valid_data:
                log.error("Ingestion and Data Validation Required Before Transformation")
                raise RuntimeError("Ingestion and Data Validation Required Before Transformation")

            raw_rows = len(self.telemetry_df)

            # First Handling Duplicated Values
            log.info("Handling Duplicated Values")

            raw_ids = self.telemetry_df["reading_id"].astype(str).str.strip()
            raw_dupe_mask = raw_ids.duplicated(keep="first")
            dupes_removed = int(raw_dupe_mask.sum())

            # Checking for overlap in duplicated rows and rejected rows
            rejected_raw_indices = (
                set(self.rejected_data["_raw_idx"].dropna().astype(int))
                if not self.rejected_data.empty and "_raw_idx" in self.telemetry_df.columns
                else set()
            )
            dupe_raw_indices = set(self.telemetry_df.index[raw_dupe_mask].astype(int))
            overlap = len(rejected_raw_indices.intersection(dupe_raw_indices))
            # Deduplicate valid rows on reading_id
            dedup_valid = self.valid_df.copy()
            dedup_valid["clean_reading_id"] = dedup_valid["reading_id"].str.strip()
            dedup_valid = dedup_valid.drop_duplicates(subset=["clean_reading_id"], keep="first")

            # Join deduplicated valid telemetry with sensor metadata
            sensors = self.sensor_df.copy()
            sensors["sensor_id"] = sensors["sensor_id"].astype(str).str.strip()
            sensors["min_safe"] = pd.to_numeric(sensors["min_safe"], errors="coerce")
            sensors["max_safe"] = pd.to_numeric(sensors["max_safe"], errors="coerce")

            joined = dedup_valid.merge(
                sensors[["sensor_id", "subsystem", "unit", "min_safe", "max_safe"]],
                left_on="clean_sensor_id",
                right_on="sensor_id",
                how="inner",
            )

            # Compute breach status and breach amount
            below_min = joined["numeric_value"] < joined["min_safe"]
            above_max = joined["numeric_value"] > joined["max_safe"]
            joined["is_breach"] = (below_min | above_max).astype(int)

            joined["breach_amount"] = np.where(
                below_min,
                (joined["min_safe"] - joined["numeric_value"]).round(4),
                np.where(
                    above_max,
                    (joined["numeric_value"] - joined["max_safe"]).round(4),
                    0.0,
                ),
            )
            joined["status"] = np.where(joined["is_breach"] == 1, "breach", "normal")
            joined["timestamp_utc"] = joined["parsed_timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")

            curated_cols = [
                "clean_reading_id",
                "timestamp_utc",
                "clean_sensor_id",
                "subsystem",
                "unit",
                "numeric_value",
                "min_safe",
                "max_safe",
                "is_breach",
                "breach_amount",
                "status",
                "packet_status",
            ]
            # Keep only columns that exist
            available_cols = [c for c in curated_cols if c in joined.columns]
            self.accepted_data = joined[available_cols].rename(
                columns={"clean_reading_id": "reading_id", "clean_sensor_id": "sensor_id", "numeric_value": "value"}
            )

            self.normal_data = self.accepted_data[self.accepted_data["status"] == "normal"].copy()
            self.breach_data = self.accepted_data[self.accepted_data["status"] == "breach"].copy()

            accepted_rows = len(self.accepted_data)
            rejected_rows = len(self.rejected_data)

            # Balance equation: raw_rows = accepted_rows + rejected_rows + duplicates_removed - overlap
            balanced_total = accepted_rows + rejected_rows + dupes_removed - overlap
            if balanced_total != raw_rows:
                log.warning(
                    "Reconciliation mismatch: raw=%d vs computed=%d (accepted=%d, rejected=%d, dups=%d, overlap=%d)",
                    raw_rows,
                    balanced_total,
                    accepted_rows,
                    rejected_rows,
                    dupes_removed,
                    overlap,
                )

            self.reconciliation = {
                "raw_rows": raw_rows,
                "accepted_rows": accepted_rows,
                "rejected_rows": rejected_rows,
                "duplicates_removed": dupes_removed,
                "overlap": overlap,
                "normal_rows": len(self.normal_data),
                "breach_rows": len(self.breach_data),
            }
            log.info("Transform & reconciliation summary: %s", self.reconciliation)
            return self.accepted_data
        except Exception as e:
            log.error(f"Transformation Error: {e}")
            raise ValueError(f"Transformation Error: {e}")

    def store_data(self, curated_dir: str | Path = "data/curated", db_name: str = "telemetry.db") -> Path:
        """Step 4: Save curated CSVs and write clean/rejected/reconciliation tables to SQLite."""
        if self.accepted_data is None:
            raise RuntimeError("Transform data before storing.")

        out_dir = Path(curated_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        db_path = out_dir / db_name

        # Save separate curated outputs (normal, breach, and rejected audit)
        self.normal_data.to_csv(out_dir / "normal_telemetry.csv", index=False)
        self.breach_data.to_csv(out_dir / "breach_telemetry.csv", index=False)
        self.rejected_data.to_csv(out_dir / "rejected_telemetry.csv", index=False)

        with sqlite3.connect(db_path) as conn:
            self.accepted_data.to_sql("accepted_telemetry", conn, if_exists="replace", index=False)
            self.normal_data.to_sql("normal_telemetry", conn, if_exists="replace", index=False)
            self.breach_data.to_sql("breach_telemetry", conn, if_exists="replace", index=False)

            rej_to_store = (
                self.rejected_data.drop(columns=["_raw_idx"], errors="ignore")
                if not self.rejected_data.empty
                else pd.DataFrame(columns=["reading_id", "timestamp", "sensor_id", "value", "rejection_reason"])
            )
            rej_to_store.to_sql("rejected_telemetry", conn, if_exists="replace", index=False)

            recon_df = pd.DataFrame([self.reconciliation])
            recon_df.to_sql("reconciliation_summary", conn, if_exists="replace", index=False)

        log.info("Stored outputs to %s and SQLite database %s", out_dir, db_path)
        return db_path

    def run(self, raw_dir: str | Path = "./data/raw/", curated_dir: str | Path = "data/curated") -> dict[str, int]:
        """Execute the full pipeline end-to-end."""
        self.ingest_data(raw_dir)
        self.validate_data()
        self.transform_data()
        self.store_data(curated_dir=curated_dir)
        return self.reconciliation

