"""Agmarknet (data.gov.in) mandi price client with Parquet snapshot fallback."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import httpx
import pandas as pd

from agroscore_mrm.config import settings
from agroscore_mrm.data_feeds.http_client import (
    TelemetryFetchError,
    fetch_json_with_retry,
)
from agroscore_mrm.engine.manifest import DATA_BOUNDARY, sha256_bytes

AGMARKNET_RESOURCE_ID: Final[str] = "9ef84268-d588-465a-a308-a864a43d0070"
AGMARKNET_URL: Final[str] = f"https://api.data.gov.in/resource/{AGMARKNET_RESOURCE_ID}"

MANDI_COLUMNS: Final[list[str]] = [
    "market_date",
    "state",
    "district",
    "market",
    "commodity",
    "variety",
    "min_price",
    "max_price",
    "modal_price",
]


def normalize_agmarknet_records(records: list[dict[str, Any]]) -> pd.DataFrame:
    """Normalize raw data.gov.in records into canonical mandi_daily schema."""
    if not records:
        return pd.DataFrame(columns=MANDI_COLUMNS)

    rows: list[dict[str, Any]] = []
    for rec in records:
        lower = {str(k).strip().lower(): v for k, v in rec.items()}
        raw_date = lower.get("arrival_date") or lower.get("market_date") or lower.get("date")
        if not raw_date:
            continue
        parsed_date = pd.to_datetime(raw_date, dayfirst=True, errors="coerce")
        if pd.isna(parsed_date):
            continue

        rows.append(
            {
                "market_date": parsed_date.date(),
                "state": str(lower.get("state", "")).strip(),
                "district": str(lower.get("district", "")).strip(),
                "market": str(lower.get("market", "")).strip(),
                "commodity": str(lower.get("commodity", "")).strip(),
                "variety": str(lower.get("variety", "Other")).strip() or "Other",
                "min_price": pd.to_numeric(lower.get("min_price"), errors="coerce"),
                "max_price": pd.to_numeric(lower.get("max_price"), errors="coerce"),
                "modal_price": pd.to_numeric(lower.get("modal_price"), errors="coerce"),
            }
        )
    if not rows:
        return pd.DataFrame(columns=MANDI_COLUMNS)
    df = pd.DataFrame(rows, columns=MANDI_COLUMNS)
    return df.dropna(subset=["modal_price"]).reset_index(drop=True)


def _fallback_snapshot(
    snapshot_path: Path,
    fallback_reason: str,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    if snapshot_path.exists():
        df = pd.read_parquet(snapshot_path)
        digest = sha256_bytes(df.to_csv(index=False).encode("utf-8"))
        return df, {
            "source": "agmarknet_snapshot",
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "is_cached": True,
            "fallback_reason": fallback_reason,
            "input_sha256": digest,
            "data_boundary": DATA_BOUNDARY,
        }
    empty = pd.DataFrame(columns=MANDI_COLUMNS)
    return empty, {
        "source": "agmarknet_empty",
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "is_cached": True,
        "fallback_reason": "missing_api_key_and_snapshot"
        if "missing_api_key" in fallback_reason
        else fallback_reason,
        "input_sha256": sha256_bytes(b""),
        "data_boundary": DATA_BOUNDARY,
    }


async def fetch_agmarknet_prices(
    districts: list[str] | None = None,
    *,
    api_key: str | None = None,
    snapshot_path: Path | None = None,
    client: httpx.AsyncClient | None = None,
    limit: int = 500,
    max_pages: int = 5,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Fetch mandi prices from data.gov.in with clean Parquet snapshot fallback."""
    key = api_key if api_key is not None else settings.data_gov_api_key
    snap = snapshot_path or (settings.snapshots_dir / "agmarknet_5dist.parquet")

    if not key.strip():
        return _fallback_snapshot(snap, "missing_api_key")

    all_records: list[dict[str, Any]] = []
    try:
        for page in range(max_pages):
            params: dict[str, Any] = {
                "api-key": key,
                "format": "json",
                "limit": limit,
                "offset": page * limit,
            }
            payload = await fetch_json_with_retry(AGMARKNET_URL, params=params, client=client)
            records = payload.get("records", [])
            if not records:
                break
            all_records.extend(records)
            if len(records) < limit:
                break
    except TelemetryFetchError as exc:
        return _fallback_snapshot(snap, f"upstream_error: {exc}")

    df = normalize_agmarknet_records(all_records)
    if districts and not df.empty:
        wanted = {d.lower() for d in districts}
        df = df[df["district"].str.lower().isin(wanted)].reset_index(drop=True)

    digest = sha256_bytes(df.to_csv(index=False).encode("utf-8"))
    return df, {
        "source": "data_gov_agmarknet",
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "is_cached": False,
        "fallback_reason": None,
        "input_sha256": digest,
        "data_boundary": DATA_BOUNDARY,
    }
