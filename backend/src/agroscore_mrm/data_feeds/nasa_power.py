"""NASA POWER secondary agroclimatology check."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Final

import httpx
import numpy as np
import pandas as pd

from agroscore_mrm.config import DISTRICT_COORDINATES
from agroscore_mrm.data_feeds.http_client import fetch_json_with_retry
from agroscore_mrm.engine.manifest import DATA_BOUNDARY, sha256_bytes

NASA_POWER_URL: Final[str] = "https://power.larc.nasa.gov/api/temporal/daily/point"


async def fetch_nasa_power_daily(
    district: str,
    start_date: str,
    end_date: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Fetch NASA POWER daily T2M, PRECTOTCORR, RH2M and replace -999 fill values with NaN."""
    lat, lon = DISTRICT_COORDINATES[district]
    params = {
        "community": "AG",
        "parameters": "T2M,PRECTOTCORR,RH2M",
        "latitude": lat,
        "longitude": lon,
        "start": start_date.replace("-", ""),
        "end": end_date.replace("-", ""),
        "format": "JSON",
    }
    payload = await fetch_json_with_retry(NASA_POWER_URL, params=params, client=client)
    param_data = payload.get("properties", {}).get("parameter", {})
    t2m = param_data.get("T2M", {})
    precip = param_data.get("PRECTOTCORR", {})
    rh2m = param_data.get("RH2M", {})

    dates = sorted(set(t2m.keys()) | set(precip.keys()) | set(rh2m.keys()))
    rows = []
    for d in dates:
        rows.append(
            {
                "district": district,
                "obs_date": pd.to_datetime(d, format="%Y%m%d").date(),
                "t2m": float(t2m.get(d, np.nan)),
                "prectotcorr": float(precip.get(d, np.nan)),
                "rh2m": float(rh2m.get(d, np.nan)),
            }
        )
    df = pd.DataFrame(rows)
    if not df.empty:
        for col in ("t2m", "prectotcorr", "rh2m"):
            df[col] = df[col].replace(-999.0, np.nan)

    digest = sha256_bytes(df.to_csv(index=False).encode("utf-8"))
    provenance = {
        "source": "nasa_power",
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "is_cached": False,
        "fallback_reason": None,
        "input_sha256": digest,
        "data_boundary": DATA_BOUNDARY,
    }
    return df, provenance


def compute_reanalysis_disagreement(
    open_meteo_df: pd.DataFrame,
    nasa_df: pd.DataFrame,
) -> dict[str, float | int | None]:
    """Compute daily temperature & precipitation Pearson r and MAE over overlapping dates."""
    if open_meteo_df.empty or nasa_df.empty:
        return {
            "overlap_days": 0,
            "temp_pearson_r": None,
            "temp_mae": None,
            "precip_pearson_r": None,
            "precip_mae": None,
        }

    om = open_meteo_df.copy()
    na = nasa_df.copy()
    om["obs_date"] = pd.to_datetime(om["obs_date"]).dt.date
    na["obs_date"] = pd.to_datetime(na["obs_date"]).dt.date
    merged = pd.merge(om, na, on="obs_date", how="inner")

    temp_pair = merged[["temperature_2m_mean", "t2m"]].dropna()
    precip_pair = merged[["precipitation_sum", "prectotcorr"]].dropna()

    temp_r = (
        float(temp_pair["temperature_2m_mean"].corr(temp_pair["t2m"]))
        if len(temp_pair) >= 2 and temp_pair["temperature_2m_mean"].std() > 0 and temp_pair["t2m"].std() > 0
        else None
    )
    temp_mae = (
        float(np.abs(temp_pair["temperature_2m_mean"] - temp_pair["t2m"]).mean())
        if not temp_pair.empty
        else None
    )
    precip_r = (
        float(precip_pair["precipitation_sum"].corr(precip_pair["prectotcorr"]))
        if len(precip_pair) >= 2
        and precip_pair["precipitation_sum"].std() > 0
        and precip_pair["prectotcorr"].std() > 0
        else None
    )
    precip_mae = (
        float(np.abs(precip_pair["precipitation_sum"] - precip_pair["prectotcorr"]).mean())
        if not precip_pair.empty
        else None
    )

    return {
        "overlap_days": len(merged),
        "temp_pearson_r": temp_r,
        "temp_mae": temp_mae,
        "precip_pearson_r": precip_r,
        "precip_mae": precip_mae,
    }
