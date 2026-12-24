"""DuckDB storage wrapper for telemetry caching and audit run logging."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from agroscore_mrm.config import settings


class TelemetryStore:
    """Thread-safe, short-lived-connection DuckDB wrapper for telemetry & audit runs."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or settings.duckdb_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[duckdb.DuckDBPyConnection]:
        conn = duckdb.connect(str(self.db_path))
        try:
            yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS climate_daily (
                    district VARCHAR NOT NULL,
                    obs_date DATE NOT NULL,
                    source VARCHAR NOT NULL,
                    temperature_2m_max DOUBLE,
                    temperature_2m_min DOUBLE,
                    temperature_2m_mean DOUBLE,
                    precipitation_sum DOUBLE,
                    et0_fao_evapotranspiration DOUBLE,
                    soil_moisture_0_to_100cm DOUBLE,
                    fetched_at TIMESTAMP NOT NULL,
                    PRIMARY KEY (district, obs_date)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS mandi_daily (
                    market_date DATE NOT NULL,
                    state VARCHAR NOT NULL,
                    district VARCHAR NOT NULL,
                    market VARCHAR NOT NULL,
                    commodity VARCHAR NOT NULL,
                    variety VARCHAR NOT NULL,
                    min_price DOUBLE,
                    max_price DOUBLE,
                    modal_price DOUBLE,
                    fetched_at TIMESTAMP NOT NULL,
                    PRIMARY KEY (market_date, state, district, market, commodity, variety)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS fetch_log (
                    cache_key VARCHAR PRIMARY KEY,
                    feed_name VARCHAR NOT NULL,
                    fetched_at TIMESTAMP NOT NULL,
                    row_count INTEGER NOT NULL,
                    input_sha256 VARCHAR NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS risk_runs (
                    run_id VARCHAR PRIMARY KEY,
                    created_at TIMESTAMP NOT NULL,
                    source VARCHAR NOT NULL,
                    model_version VARCHAR NOT NULL,
                    data_boundary VARCHAR NOT NULL,
                    input_sha256 VARCHAR NOT NULL,
                    payload_json VARCHAR NOT NULL
                )
                """
            )

    def is_cache_fresh(self, cache_key: str, ttl_hours: int) -> bool:
        """Return True if cache_key was fetched within ttl_hours."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=ttl_hours)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT fetched_at FROM fetch_log WHERE cache_key = ?",
                [cache_key],
            ).fetchone()
        if row is None:
            return False
        fetched_at: datetime = row[0]
        return fetched_at >= cutoff

    def record_fetch(
        self,
        cache_key: str,
        feed_name: str,
        row_count: int,
        input_sha256: str,
    ) -> None:
        """Upsert fetch_log entry for TTL tracking."""
        now = datetime.now(UTC).replace(tzinfo=None)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO fetch_log
                    (cache_key, feed_name, fetched_at, row_count, input_sha256)
                VALUES (?, ?, ?, ?, ?)
                """,
                [cache_key, feed_name, now, row_count, input_sha256],
            )

    def upsert_climate_daily(self, df: pd.DataFrame) -> int:
        """Upsert daily climate rows into climate_daily."""
        if df.empty:
            return 0
        now = datetime.now(UTC).replace(tzinfo=None)
        work = df.copy()
        work["fetched_at"] = now
        cols = [
            "district",
            "obs_date",
            "source",
            "temperature_2m_max",
            "temperature_2m_min",
            "temperature_2m_mean",
            "precipitation_sum",
            "et0_fao_evapotranspiration",
            "soil_moisture_0_to_100cm",
            "fetched_at",
        ]
        for c in cols:
            if c not in work.columns:
                work[c] = None
        work = work[cols]
        with self._connect() as conn:
            conn.register("_climate_stage", work)
            conn.execute(
                """
                INSERT OR REPLACE INTO climate_daily
                SELECT
                    district,
                    CAST(obs_date AS DATE),
                    source,
                    temperature_2m_max,
                    temperature_2m_min,
                    temperature_2m_mean,
                    precipitation_sum,
                    et0_fao_evapotranspiration,
                    soil_moisture_0_to_100cm,
                    fetched_at
                FROM _climate_stage
                """
            )
            conn.unregister("_climate_stage")
        return len(work)

    def get_climate_daily(self, district: str) -> pd.DataFrame:
        """Read cached daily climate rows for a district."""
        with self._connect() as conn:
            return conn.execute(
                "SELECT * FROM climate_daily WHERE district = ? ORDER BY obs_date",
                [district],
            ).fetchdf()

    def upsert_mandi_daily(self, df: pd.DataFrame) -> int:
        """Upsert normalized Agmarknet rows into mandi_daily."""
        if df.empty:
            return 0
        now = datetime.now(UTC).replace(tzinfo=None)
        work = df.copy()
        work["fetched_at"] = now
        cols = [
            "market_date",
            "state",
            "district",
            "market",
            "commodity",
            "variety",
            "min_price",
            "max_price",
            "modal_price",
            "fetched_at",
        ]
        work = work[cols]
        with self._connect() as conn:
            conn.register("_mandi_stage", work)
            conn.execute(
                """
                INSERT OR REPLACE INTO mandi_daily
                SELECT
                    CAST(market_date AS DATE),
                    state,
                    district,
                    market,
                    commodity,
                    variety,
                    min_price,
                    max_price,
                    modal_price,
                    fetched_at
                FROM _mandi_stage
                """
            )
            conn.unregister("_mandi_stage")
        return len(work)

    def get_mandi_daily(self, district: str | None = None) -> pd.DataFrame:
        """Read cached mandi rows, optionally filtered by district."""
        with self._connect() as conn:
            if district is not None:
                return conn.execute(
                    "SELECT * FROM mandi_daily WHERE district = ? ORDER BY market_date",
                    [district],
                ).fetchdf()
            return conn.execute("SELECT * FROM mandi_daily ORDER BY market_date").fetchdf()

    def insert_risk_run(
        self,
        run_id: str,
        source: str,
        model_version: str,
        data_boundary: str,
        input_sha256: str,
        payload: dict[str, Any],
    ) -> None:
        """Persist an audit risk run."""
        now = datetime.now(UTC).replace(tzinfo=None)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO risk_runs
                    (run_id, created_at, source, model_version, data_boundary,
                     input_sha256, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    run_id,
                    now,
                    source,
                    model_version,
                    data_boundary,
                    input_sha256,
                    json.dumps(payload),
                ],
            )

    def get_risk_run(self, run_id: str) -> dict[str, Any] | None:
        """Fetch a persisted risk run by run_id."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT run_id, created_at, source, model_version, data_boundary,
                       input_sha256, payload_json
                FROM risk_runs WHERE run_id = ?
                """,
                [run_id],
            ).fetchone()
        if row is None:
            return None
        return {
            "run_id": row[0],
            "created_at": row[1].isoformat(),
            "source": row[2],
            "model_version": row[3],
            "data_boundary": row[4],
            "input_sha256": row[5],
            "payload": json.loads(row[6]),
        }

    def list_risk_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        """List recent persisted risk runs ordered by creation time descending."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT run_id, created_at, source, model_version, data_boundary, input_sha256
                FROM risk_runs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                [limit],
            ).fetchall()
        return [
            {
                "run_id": r[0],
                "created_at": r[1].isoformat(),
                "source": r[2],
                "model_version": r[3],
                "data_boundary": r[4],
                "input_sha256": r[5],
            }
            for r in rows
        ]
