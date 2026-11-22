"""
Randomized synthetic data generator for COM6453 — Scenario 2: Space Mission Telemetry.

Generates unpredictable sensor bounds, timestamps, readings, breaches, and edge cases
on each run (unless an optional --seed is explicitly passed via CLI).

Outputs:
  - data/raw/sensors_metadata.csv
  - data/raw/telemetry_readings.csv
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
import random


def _random_bounds(rng: random.Random, base_low: float, base_high: float, spread: float, decimals: int) -> tuple[float, float]:
    low = round(base_low + rng.uniform(-spread, spread), decimals)
    span = max(rng.uniform(spread * 1.5, spread * 4.0), 1.0)
    high = round(max(low + span, base_high + rng.uniform(-spread, spread)), decimals)
    return low, high


def generate_telemetry_data(
    raw_dir: Path = Path("data/raw"),
    num_readings: int = 400,
    seed: int | None = None,
) -> tuple[Path, Path, dict[str, int]]:
    # Unpredictable by default; only seeded if a seed is explicitly supplied
    rng = random.Random(seed)
    raw_dir.mkdir(parents=True, exist_ok=True)

    # 1. Dynamically generate 4 sensors with randomized safe operating thresholds
    temp_min, temp_max = _random_bounds(rng, -25.0, 60.0, 8.0, 1)
    volt_min, volt_max = _random_bounds(rng, 22.0, 33.0, 2.5, 2)
    pres_min, pres_max = _random_bounds(rng, 100.0, 250.0, 15.0, 1)
    rad_low_raw, rad_max = _random_bounds(rng, 0.0, 4.5, 0.8, 3)
    rad_min = round(max(0.0, rad_low_raw), 3)

    sensors = [
        {
            "sensor_id": "SENS-TEMP-01",
            "subsystem": "Thermal",
            "unit": "C",
            "min_safe": temp_min,
            "max_safe": temp_max,
        },
        {
            "sensor_id": "SENS-VOLT-02",
            "subsystem": "Power",
            "unit": "V",
            "min_safe": volt_min,
            "max_safe": volt_max,
        },
        {
            "sensor_id": "SENS-PRES-03",
            "subsystem": "Propulsion",
            "unit": "kPa",
            "min_safe": pres_min,
            "max_safe": pres_max,
        },
        {
            "sensor_id": "SENS-RAD-04",
            "subsystem": "Radiation",
            "unit": "mSv/h",
            "min_safe": rad_min,
            "max_safe": rad_max,
        },
    ]

    metadata_path = raw_dir / "sensors_metadata.csv"
    with metadata_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["sensor_id", "subsystem", "unit", "min_safe", "max_safe"]
        )
        writer.writeheader()
        writer.writerows(sensors)

    # 2. Randomize mission start time, step interval, and reading values
    start_time = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc) + timedelta(
        days=rng.randint(0, 300),
        hours=rng.randint(0, 23),
        minutes=rng.randint(0, 59),
    )
    current_time = start_time
    rows: list[dict[str, str]] = []

    injected_missing = 0
    injected_invalid = 0
    injected_mismatch = 0
    injected_breaches = 0

    for i in range(1, num_readings + 1):
        sensor = rng.choice(sensors)
        sid = sensor["sensor_id"]
        low = float(sensor["min_safe"])
        high = float(sensor["max_safe"])
        decimals = 3 if sid == "SENS-RAD-04" else 2

        current_time += timedelta(seconds=rng.randint(30, 300))
        ts = current_time.strftime("%Y-%m-%dT%H:%M:%SZ")

        roll = rng.random()
        if roll < 0.025:
            # Random missing value (either value or timestamp)
            injected_missing += 1
            if rng.random() < 0.7:
                rows.append(
                    {
                        "reading_id": f"RD-{rng.randint(100000, 999999)}-{i}",
                        "timestamp": ts,
                        "sensor_id": sid,
                        "value": "",
                        "packet_status": rng.choice(["NOMINAL", "DEGRADED", "UNKNOWN"]),
                    }
                )
            else:
                val = round(rng.uniform(low, high), decimals)
                rows.append(
                    {
                        "reading_id": f"RD-{rng.randint(100000, 999999)}-{i}",
                        "timestamp": "",
                        "sensor_id": sid,
                        "value": f"{val}",
                        "packet_status": rng.choice(["NOMINAL", "DEGRADED"]),
                    }
                )
        elif roll < 0.05:
            # Random invalid field (non-numeric text or physically impossible negative value)
            injected_invalid += 1
            bad_val = rng.choice(
                [
                    "NAN_ERR",
                    "CORRUPT",
                    "OUT_OF_RANGE_STR",
                    f"{round(-rng.uniform(0.5, 25.0), decimals)}",
                ]
            )
            rows.append(
                {
                    "reading_id": f"RD-{rng.randint(100000, 999999)}-{i}",
                    "timestamp": ts,
                    "sensor_id": sid,
                    "value": bad_val,
                    "packet_status": "ERROR",
                }
            )
        elif roll < 0.075:
            # Random cross-file mismatch (unknown sensor_id not in sensors_metadata.csv)
            injected_mismatch += 1
            val = round(rng.uniform(low, high), decimals)
            unknown_id = f"SENS-UNKN-{rng.randint(10, 99)}"
            rows.append(
                {
                    "reading_id": f"RD-{rng.randint(100000, 999999)}-{i}",
                    "timestamp": ts,
                    "sensor_id": unknown_id,
                    "value": f"{val}",
                    "packet_status": "UNMAPPED",
                }
            )
        else:
            # Valid reading: either normal in-range or an intentional threshold breach
            if rng.random() < rng.uniform(0.08, 0.18):
                injected_breaches += 1
                if rng.random() < 0.5 and low > 0:
                    val = round(low - rng.uniform(0.5, max(1.0, abs(low) * 0.3 + 2.0)), decimals)
                else:
                    val = round(high + rng.uniform(0.5, max(2.0, abs(high) * 0.25)), decimals)
            else:
                val = round(rng.uniform(low, high), decimals)

            rows.append(
                {
                    "reading_id": f"RD-{rng.randint(100000, 999999)}-{i}",
                    "timestamp": ts,
                    "sensor_id": sid,
                    "value": f"{val}",
                    "packet_status": rng.choice(["NOMINAL", "NOMINAL", "NOMINAL", "ALERT_FLAG"]),
                }
            )

    # 3. Randomly duplicate a variable number of existing rows (2 to 6 duplicates)
    num_dups = rng.randint(2, 6)
    duplicate_candidates = rng.sample(rows, k=min(num_dups, len(rows)))
    for dup in duplicate_candidates:
        rows.append(dict(dup))

    rng.shuffle(rows)

    readings_path = raw_dir / "telemetry_readings.csv"
    with readings_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["reading_id", "timestamp", "sensor_id", "value", "packet_status"],
        )
        writer.writeheader()
        writer.writerows(rows)

    stats = {
        "total_rows": len(rows),
        "injected_missing": injected_missing,
        "injected_invalid": injected_invalid,
        "injected_mismatch": injected_mismatch,
        "injected_duplicates": len(duplicate_candidates),
        "injected_breaches": injected_breaches,
    }

    print(f"Generated {metadata_path} with randomized safe thresholds:")
    for s in sensors:
        print(f"  - {s['sensor_id']} ({s['subsystem']}): [{s['min_safe']}, {s['max_safe']}] {s['unit']}")
    print(f"Generated {readings_path}: {stats}")
    return metadata_path, readings_path, stats


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate unpredictable synthetic telemetry CSVs.")
    parser.add_argument("--rows", type=int, default=400, help="Number of base readings to generate.")
    parser.add_argument("--seed", type=int, default=None, help="Optional integer seed for reproducible runs.")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    generate_telemetry_data(num_readings=args.rows, seed=args.seed)