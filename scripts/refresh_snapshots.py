#!/usr/bin/env python3
"""Refresh local Parquet snapshots for Open-Meteo (live + 10-year baseline) and Agmarknet."""

from __future__ import annotations

import asyncio

import httpx
import pandas as pd
from agroscore_mrm.config import DISTRICT_COORDINATES, settings
from agroscore_mrm.data_feeds.agmarknet import fetch_agmarknet_prices
from agroscore_mrm.data_feeds.open_meteo import (
    compute_seasonal_normals,
    fetch_district_baseline,
    fetch_district_live_weather,
)


async def _run() -> None:
    snap_dir = settings.snapshots_dir
    snap_dir.mkdir(parents=True, exist_ok=True)
    districts = list(DISTRICT_COORDINATES.keys())

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. 10-year ERA5 baseline
        baseline_frames: list[pd.DataFrame] = []
        daily_sm_flags: dict[str, bool] = {}
        for d in districts:
            bdf, used_daily_sm = await fetch_district_baseline(d, client=client)
            daily_sm_flags[d] = used_daily_sm
            baseline_frames.append(bdf)
            print(
                f"[baseline] {d}: {len(bdf)} rows "
                f"({bdf['obs_date'].min()}..{bdf['obs_date'].max()}), "
                f"daily_sm={used_daily_sm}"
            )
        baseline_all = pd.concat(baseline_frames, ignore_index=True)
        normals_df = compute_seasonal_normals(baseline_all)
        normals_path = snap_dir / "open_meteo_baseline_5dist.parquet"
        normals_df.to_parquet(normals_path, index=False)
        print(f"Saved {normals_path} ({len(normals_df)} rows)")

        # 2. Rolling 90-day live weather + seam
        live_frames: list[pd.DataFrame] = []
        for d in districts:
            ldf, prov = await fetch_district_live_weather(
                d, rolling_days=90, normals_df=normals_df, client=client
            )
            live_frames.append(ldf)
            print(
                f"[live] {d}: {len(ldf)} rows "
                f"({ldf['obs_date'].min()}..{ldf['obs_date'].max()}), "
                f"daily_sm={prov['used_daily_soil_moisture']}"
            )
        live_all = pd.concat(live_frames, ignore_index=True)
        live_path = snap_dir / "open_meteo_5dist.parquet"
        live_all.to_parquet(live_path, index=False)
        print(f"Saved {live_path} ({len(live_all)} rows)")

        # 3. Agmarknet (only if DATA_GOV_API_KEY is set)
        if settings.data_gov_api_key.strip():
            mandi_df, m_prov = await fetch_agmarknet_prices(districts, client=client)
            mandi_path = snap_dir / "agmarknet_5dist.parquet"
            if len(mandi_df) > 0:
                mandi_df.to_parquet(mandi_path, index=False)
                print(
                    f"Saved {mandi_path} "
                    f"({len(mandi_df)} rows, source={m_prov['source']})"
                )
            else:
                print(
                    f"[agmarknet] Empty response; preserving existing {mandi_path}."
                )
        else:
            print("[agmarknet] DATA_GOV_API_KEY not set; skipping agmarknet_5dist.parquet refresh.")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
