from logger.logger import test_logger as log
from unittest import TestCase
from pathlib import Path
import sqlite3 as sql
import pandas as pd
import os


# This class is suppossed to Query the Database with three domain queries
class TestsSQLiteDatabaseQueries(TestCase):
    
    @classmethod
    def setUp(cls):
        """This function sets up the whole test class"""
        cls.db_path = Path("data/curated/telemetry.db")

    
    # First Test
    def test_database_existence(self):
        """This function verifies the existence of the the sqlite database"""
        try:
            log.info("Testing Database Existence")

            self.assertTrue(os.path.exists(self.db_path))
            conn: sql.Connection = sql.connect(self.db_path)
            self.assertIsNotNone(conn)
            conn.close()
        
        except FileNotFoundError as e: 
            log.error(f"Unable to find database file: {e}")
            raise e
        
        except TimeoutError as e:
            log.error(f"Unable to Establish Connection with the Database: {e}")
            raise e
        
        except Exception as e:
            log.error(f"Database Existence Check Error: {e}")
            raise RuntimeError(f"Database Existence Check Error: {e}")
        
        finally:
            log.info("Database Query Test Complete")

    def test_sql_queries(self):
        """This function tests the sql queries payload to the sqlite database"""
        
        try:
            log.info("Testing Database Querying....")
            with sql.connect(self.db_path) as conn:
                # Query 1: Per-sensor summary statistics
                q1_sensor_summary = pd.read_sql_query(
                    """
                    SELECT
                        sensor_id,
                        subsystem,
                        unit,
                        COUNT(*) AS reading_count,
                        ROUND(MIN(value), 4) AS min_value,
                        ROUND(AVG(value), 4) AS avg_value,
                        ROUND(MAX(value), 4) AS max_value,
                        MIN(min_safe) AS min_safe,
                        MAX(max_safe) AS max_safe
                    FROM accepted_telemetry
                    GROUP BY sensor_id, subsystem, unit
                    ORDER BY sensor_id;
                    """,
                    conn,
                )

                # Query 2: Threshold breach counts, breach rates (%), and severity by sensor
                q2_breach_summary = pd.read_sql_query(
                    """
                    SELECT
                        sensor_id,
                        subsystem,
                        COUNT(*) AS total_valid_readings,
                        SUM(is_breach) AS breach_count,
                        ROUND(100.0 * SUM(is_breach) / COUNT(*), 2) AS breach_rate_pct,
                        ROUND(AVG(CASE WHEN is_breach = 1 THEN breach_amount END), 4) AS avg_breach_severity,
                        ROUND(MAX(breach_amount), 4) AS max_breach_severity
                    FROM accepted_telemetry
                    GROUP BY sensor_id, subsystem
                    ORDER BY breach_count DESC, sensor_id;
                    """,
                    conn,
                )

                # Query 3: Readings and breaches grouped by hourly UTC window and packet_status
                q3_hourly_packet_summary = pd.read_sql_query(
                    """
                    SELECT
                        SUBSTR(timestamp_utc, 1, 13) || ':00Z' AS hour_bucket_utc,
                        packet_status,
                        COUNT(*) AS reading_count,
                        SUM(is_breach) AS breach_count
                    FROM accepted_telemetry
                    GROUP BY hour_bucket_utc, packet_status
                    ORDER BY hour_bucket_utc, packet_status;
                    """,
                    conn,
                )

            # Assertion Tests
            self.assertIsInstance(q1_sensor_summary, pd.DataFrame)
            self.assertIsInstance(q2_breach_summary, pd.DataFrame)
            self.assertIsInstance(q3_hourly_packet_summary, pd.DataFrame)
        
        except Exception as e:
            log.error(f"SQL Queries Payload Error: {e}")
            raise RuntimeError(f"SQL Queries Payload Error: {e}")

        finally:
            log.info("SQL Queries Payload Test Completed")