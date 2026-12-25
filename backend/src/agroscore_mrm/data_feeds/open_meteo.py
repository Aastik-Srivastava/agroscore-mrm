"""Open-Meteo ERA5 Archive + Forecast seam client with 10-year seasonal anomaly z-scores."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any, Final

import httpx
import numpy as np
import pandas as pd

from agroscore_mrm.config import (
    DISTRICT_COORDINATES,
    ERA5_BASELINE_END,
    ERA5_BASELINE_START,
)
from agroscore_mrm.data_feeds.http_client import fetch_json_with_retry
from agroscore_mrm.engine.manifest import DATA_BOUNDARY, sha256_bytes

ARCHIVE_URL: Final[str] = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL: Final[str] = "https://api.open-meteo.com/v1/forecast"

SEAM_DAILY_VARS: Final[tuple[str, ...]] = (
    "temperature_2m_max",
    "temperature_2m_min",
    "temperature_2m_mean",
    "precipitation_sum",
    "et0_fao_evapotranspiration",
)

HOURLY_SOIL_VARS: Final[tuple[str, ...]] = (
    "soil_moisture_0_to_7cm",
    "soil_moisture_7_to_28cm",
    "soil_moisture_28_to_100cm",
)


def _daily_payload_to_df(
    district: str,
    payload: dict[str, Any],
    source_tag: str,
) -> pd.DataFrame:
    daily = payload.get("daily", {})
    times = daily.get("time", [])
    if not times:
        return pd.DataFrame()
    data: dict[str, Any] = {
        "district": district,
        "obs_date": pd.to_datetime(times).date,
        "source": source_tag,
    }
    for var in SEAM_DAILY_VARS:
        data[var] = daily.get(var, [np.nan] * len(times))
    if "soil_moisture_0_to_100cm_mean" in daily:
        data["soil_moisture_0_to_100cm"] = daily["soil_moisture_0_to_100cm_mean"]
    else:
        data["soil_moisture_0_to_100cm"] = np.nan
    return pd.DataFrame(data)


def _hourly_soil_to_daily(payload: dict[str, Any]) -> pd.DataFrame:
    """Aggregate hourly 0-7, 7-28, 28-100cm ERA5 soil moisture with depth weights (7, 21, 72)."""
    hourly = payload.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return pd.DataFrame(columns=["obs_date", "soil_moisture_0_to_100cm"])
    s1 = pd.to_numeric(pd.Series(hourly.get("soil_moisture_0_to_7cm")), errors="coerce")
    s2 = pd.to_numeric(pd.Series(hourly.get("soil_moisture_7_to_28cm")), errors="coerce")
    s3 = pd.to_numeric(pd.Series(hourly.get("soil_moisture_28_to_100cm")), errors="coerce")
    weighted = (7.0 * s1 + 21.0 * s2 + 72.0 * s3) / 100.0
    hdf = pd.DataFrame(
        {
            "obs_date": pd.to_datetime(times).date,
            "soil_moisture_0_to_100cm": weighted,
        }
    )
    return hdf.groupby("obs_date", as_index=False)["soil_moisture_0_to_100cm"].mean()


def splice_archive_and_forecast(
    archive_df: pd.DataFrame,
    forecast_df: pd.DataFrame,
) -> pd.DataFrame:
    """Splice Archive + Forecast seam, preferring Archive on overlapping dates.

    Forecast soil moisture is NEVER spliced onto Archive soil moisture.
    """
    if archive_df.empty and forecast_df.empty:
        return pd.DataFrame()
    f_clean = forecast_df.copy()
    if not f_clean.empty:
        # Strictly forbid splicing Forecast soil moisture onto ERA5
        f_clean["soil_moisture_0_to_100cm"] = np.nan

    combined = pd.concat([archive_df, f_clean], ignore_index=True)
    # Archive rows first so drop_duplicates(..., keep="first") prefers Archive
    combined["_priority"] = np.where(combined["source"] == "open_meteo_archive", 0, 1)
    combined = (
        combined.sort_values(["obs_date", "_priority"])
        .drop_duplicates(subset=["district", "obs_date"], keep="first")
        .drop(columns=["_priority"])
        .sort_values("obs_date")
        .reset_index(drop=True)
    )
    return combined


async def fetch_era5_archive(
    district: str,
    start_date: str,
    end_date: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> tuple[pd.DataFrame, bool]:
    """Fetch ERA5 archive daily variables + soil moisture (daily or weighted hourly)."""
    lat, lon = DISTRICT_COORDINATES[district]
    params: dict[str, Any] = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start_date,
        "end_date": end_date,
        "daily": ",".join([*SEAM_DAILY_VARS, "soil_moisture_0_to_100cm_mean"]),
        "timezone": "Asia/Kolkata",
    }
    payload = await fetch_json_with_retry(ARCHIVE_URL, params=params, client=client, timeout=30.0)
    df = _daily_payload_to_df(district, payload, "open_meteo_archive")
    used_daily_sm = (
        not df.empty
        and "soil_moisture_0_to_100cm" in df.columns
        and df["soil_moisture_0_to_100cm"].notna().any()
    )
    if not used_daily_sm and not df.empty:
        hourly_params: dict[str, Any] = {
            "latitude": lat,
            "longitude": lon,
            "start_date": start_date,
            "end_date": end_date,
            "hourly": ",".join(HOURLY_SOIL_VARS),
            "timezone": "Asia/Kolkata",
        }
        h_payload = await fetch_json_with_retry(
            ARCHIVE_URL, params=hourly_params, client=client, timeout=30.0
        )
        sm_daily = _hourly_soil_to_daily(h_payload)
        if not sm_daily.empty:
            df = df.drop(columns=["soil_moisture_0_to_100cm"]).merge(
                sm_daily, on="obs_date", how="left"
            )
    return df, used_daily_sm


async def fetch_forecast_bridge(
    district: str,
    *,
    past_days: int = 7,
    client: httpx.AsyncClient | None = None,
) -> pd.DataFrame:
    """Fetch Forecast past_days=7 for temp/precip/ET0 only (no soil moisture)."""
    lat, lon = DISTRICT_COORDINATES[district]
    params: dict[str, Any] = {
        "latitude": lat,
        "longitude": lon,
        "daily": ",".join(SEAM_DAILY_VARS),
        "past_days": past_days,
        "forecast_days": 1,
        "timezone": "Asia/Kolkata",
    }
    payload = await fetch_json_with_retry(FORECAST_URL, params=params, client=client)
    return _daily_payload_to_df(district, payload, "open_meteo_forecast")


def compute_seasonal_normals(baseline_df: pd.DataFrame) -> pd.DataFrame:
    """Compute day-of-year (±15-day window) mean, std, P10, P90 from 2015-2024 baseline."""
    if baseline_df.empty:
        return pd.DataFrame()
    work = baseline_df.copy()
    work["doy"] = pd.to_datetime(work["obs_date"]).dt.day_of_year
    metrics_cols = [
        "temperature_2m_mean",
        "precipitation_sum",
        "et0_fao_evapotranspiration",
        "soil_moisture_0_to_100cm",
    ]
    rows: list[dict[str, Any]] = []
    for district, grp in work.groupby("district"):
        doys = grp["doy"].to_numpy()
        for target_doy in range(1, 367):
            diff = np.abs(doys - target_doy)
            circ_diff = np.minimum(diff, 366 - diff)
            window = grp[circ_diff <= 15]
            row: dict[str, Any] = {"district": district, "doy": target_doy}
            for col in metrics_cols:
                vals = window[col].dropna().to_numpy(dtype=float)
                if len(vals) > 0:
                    row[f"{col}_mean"] = float(np.mean(vals))
                    row[f"{col}_std"] = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
                    row[f"{col}_p10"] = float(np.quantile(vals, 0.10))
                    row[f"{col}_p90"] = float(np.quantile(vals, 0.90))
                else:
                    row[f"{col}_mean"] = np.nan
                    row[f"{col}_std"] = np.nan
                    row[f"{col}_p10"] = np.nan
                    row[f"{col}_p90"] = np.nan
            rows.append(row)
    return pd.DataFrame(rows)


def attach_anomaly_zscores(
    live_df: pd.DataFrame,
    normals_df: pd.DataFrame,
) -> pd.DataFrame:
    """Attach seasonal z-scores and P10/P90 bands to live_df."""
    if live_df.empty or normals_df.empty:
        return live_df
    work = live_df.copy()
    work["doy"] = pd.to_datetime(work["obs_date"]).dt.day_of_year
    merged = work.merge(normals_df, on=["district", "doy"], how="left")
    for col in (
        "temperature_2m_mean",
        "precipitation_sum",
        "et0_fao_evapotranspiration",
        "soil_moisture_0_to_100cm",
    ):
        std = merged[f"{col}_std"].replace(0.0, np.nan)
        merged[f"{col}_z"] = (merged[col] - merged[f"{col}_mean"]) / std
    return merged.drop(columns=["doy"])


async def fetch_district_live_weather(
    district: str,
    *,
    rolling_days: int = 90,
    normals_df: pd.DataFrame | None = None,
    client: httpx.AsyncClient | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Fetch rolling live window (Archive + Forecast seam) and attach anomaly z-scores."""
    today = date.today()
    start_d = (today - timedelta(days=rolling_days)).isoformat()
    end_d = today.isoformat()

    archive_df, used_daily_sm = await fetch_era5_archive(
        district, start_d, end_d, client=client
    )
    forecast_df = await fetch_forecast_bridge(district, past_days=7, client=client)
    spliced = splice_archive_and_forecast(archive_df, forecast_df)
    if normals_df is not None and not normals_df.empty:
        spliced = attach_anomaly_zscores(spliced, normals_df)

    digest = sha256_bytes(spliced.to_csv(index=False).encode("utf-8"))
    provenance = {
        "source": "open_meteo_era5_forecast_seam",
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "is_cached": False,
        "fallback_reason": None,
        "used_daily_soil_moisture": used_daily_sm,
        "input_sha256": digest,
        "data_boundary": DATA_BOUNDARY,
    }
    return spliced, provenance


async def fetch_district_baseline(
    district: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> tuple[pd.DataFrame, bool]:
    """Fetch 2015-01-01..2024-12-31 ERA5 baseline for one district."""
    return await fetch_era5_archive(
        district, ERA5_BASELINE_START, ERA5_BASELINE_END, client=client
    )
