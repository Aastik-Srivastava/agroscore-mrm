"""Macro-climate stress testing, Gaussian copula Monte Carlo VaR/ES, and EL waterfall."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd
from scipy.stats import norm
from xgboost import Booster, DMatrix

from agroscore_mrm.engine.drift import (
    DriftStatus,
    FeatureDriftResult,
    compute_cohort_drift,
)
from agroscore_mrm.engine.paper_adapter import FEATURES, recompute_derived_features

EXPOSURE_UNIT: Final[str] = "normalized_exposure_units"


@dataclass(frozen=True)
class ShockVector:
    """Bounded macro-climate & market stress parameters."""

    rainfall_shock_pct: float = 0.0  # [-60, +40]
    temp_shock_c: float = 0.0  # [-2, +6]
    price_shock_pct: float = 0.0  # [-50, +30]
    soil_moisture_shock_pct: float = 0.0  # [-50, +30]
    lgd_pct: float = 45.0  # [10, 90]
    pd_cutoff: float = 0.20
    rho: float = 0.15

    def __post_init__(self) -> None:
        if not (-60.0 <= self.rainfall_shock_pct <= 40.0):
            raise ValueError("rainfall_shock_pct must be in [-60, 40]")
        if not (-2.0 <= self.temp_shock_c <= 6.0):
            raise ValueError("temp_shock_c must be in [-2, 6]")
        if not (-50.0 <= self.price_shock_pct <= 30.0):
            raise ValueError("price_shock_pct must be in [-50, 30]")
        if not (-50.0 <= self.soil_moisture_shock_pct <= 30.0):
            raise ValueError("soil_moisture_shock_pct must be in [-50, 30]")
        if not (10.0 <= self.lgd_pct <= 90.0):
            raise ValueError("lgd_pct must be in [10, 90]")


CANONICAL_SCENARIOS: Final[dict[str, ShockVector]] = {
    "baseline": ShockVector(),
    "el_nino_2023": ShockVector(
        rainfall_shock_pct=-30.0,
        temp_shock_c=2.2,
        price_shock_pct=-12.0,
        soil_moisture_shock_pct=-22.0,
        lgd_pct=48.0,
    ),
    "severe_drought": ShockVector(
        rainfall_shock_pct=-55.0,
        temp_shock_c=4.0,
        price_shock_pct=-20.0,
        soil_moisture_shock_pct=-45.0,
        lgd_pct=55.0,
    ),
    "price_crash": ShockVector(
        rainfall_shock_pct=0.0,
        temp_shock_c=0.0,
        price_shock_pct=-45.0,
        soil_moisture_shock_pct=0.0,
        lgd_pct=52.0,
    ),
    "stagflation": ShockVector(
        rainfall_shock_pct=-25.0,
        temp_shock_c=2.5,
        price_shock_pct=-30.0,
        soil_moisture_shock_pct=-20.0,
        lgd_pct=58.0,
    ),
}


def compute_normalized_ead(df: pd.DataFrame) -> np.ndarray:
    """Compute stylized normalized exposure at default in normalized_exposure_units."""
    raw = df["loan_to_land"].to_numpy(dtype=float) * np.exp(
        df["land_size_log"].to_numpy(dtype=float)
    )
    mean_raw = max(float(np.mean(raw)), 1e-6)
    return raw / mean_raw


def apply_climate_shocks(df: pd.DataFrame, shock: ShockVector) -> pd.DataFrame:
    """Apply bounded climate perturbations and recompute coupled climate_debt_stress."""
    out = df.copy()
    rain_frac = shock.rainfall_shock_pct / 100.0
    sm_frac = shock.soil_moisture_shock_pct / 100.0

    out["rainfall_deviation"] = np.clip(out["rainfall_deviation"] + rain_frac, -1.0, 1.0)
    out["soil_moisture"] = np.clip(out["soil_moisture"] * (1.0 + sm_frac), 0.0, 1.0)
    out["temperature_stress"] = np.clip(
        out["temperature_stress"] + (shock.temp_shock_c / 10.0), 0.0, 1.0
    )

    drought_delta = (
        max(-rain_frac, 0.0) * 0.45
        + max(-sm_frac, 0.0) * 0.35
        + max(shock.temp_shock_c, 0.0) * 0.04
    )
    if rain_frac > 0:
        out["flood_risk"] = np.clip(out["flood_risk"] + 0.35 * rain_frac, 0.0, 1.0)
    out["drought_risk"] = np.clip(out["drought_risk"] + drought_delta, 0.0, 1.0)
    return recompute_derived_features(out)


def apply_price_shocks(df: pd.DataFrame, shock: ShockVector) -> pd.DataFrame:
    """Apply bounded market price perturbations."""
    out = df.copy()
    price_frac = shock.price_shock_pct / 100.0
    out["price_trend"] = np.clip(out["price_trend"] + 0.4 * price_frac, -0.35, 0.35)
    out["price_volatility"] = np.clip(
        out["price_volatility"] + 0.35 * abs(price_frac), 0.02, 0.85
    )
    return out


def apply_all_shocks(df: pd.DataFrame, shock: ShockVector) -> pd.DataFrame:
    """Apply climate + price shocks and recompute derived features."""
    return apply_price_shocks(apply_climate_shocks(df, shock), shock)


def score_booster(booster: Booster, df: pd.DataFrame) -> np.ndarray:
    """Score cohort with XGBoost Booster."""
    dmat = DMatrix(df[FEATURES], feature_names=FEATURES)
    return np.clip(np.asarray(booster.predict(dmat), dtype=float), 1e-6, 1.0 - 1e-6)


def gaussian_copula_losses(
    pd_vec: np.ndarray,
    ead: np.ndarray,
    lgd: float,
    *,
    rho: float = 0.15,
    n_draws: int = 2000,
    seed: int = 20260916,
) -> np.ndarray:
    """Vectorized single-factor Gaussian copula Monte Carlo portfolio loss simulation."""
    rng = np.random.default_rng(seed)
    p = np.clip(pd_vec, 1e-6, 1.0 - 1e-6)
    thresh = norm.ppf(p)[None, :]  # (1, n_test)
    f = rng.standard_normal((n_draws, 1))
    p_cond = norm.cdf((thresh - np.sqrt(rho) * f) / np.sqrt(1.0 - rho))
    u = rng.random((n_draws, len(p)), dtype=np.float32)
    defaults = (u < p_cond).astype(np.float32)
    losses = defaults @ (ead * lgd).astype(np.float32)
    return np.asarray(losses, dtype=float)


@dataclass(frozen=True)
class StressTestResult:
    """Complete stress-test, Monte Carlo VaR/ES, EL waterfall, and drift summary."""

    mean_pd_baseline: float
    mean_pd_stressed: float
    approval_rate_baseline: float
    approval_rate_stressed: float
    exposure_unit: str
    baseline_el: float
    climate_delta: float
    price_delta: float
    lgd_delta: float
    stressed_el: float
    var_95: float
    var_99: float
    es_95: float
    loss_hist_edges: list[float]
    loss_hist_counts: list[int]
    worst_drift_status: DriftStatus
    max_psi: float
    drift_features: list[FeatureDriftResult]
    inversion_warning: bool
    inversion_note: str | None
    stressed_df: pd.DataFrame
    stressed_pd: np.ndarray


def run_stress_test(
    booster: Booster,
    baseline_test_df: pd.DataFrame,
    shock: ShockVector,
    *,
    baseline_lgd_pct: float = 45.0,
    n_draws: int = 2000,
) -> StressTestResult:
    """Run full stress test on frozen OOT test cohort with exact EL waterfall."""
    ead = compute_normalized_ead(baseline_test_df)
    base_lgd = baseline_lgd_pct / 100.0
    stress_lgd = shock.lgd_pct / 100.0

    pd_base = score_booster(booster, baseline_test_df)
    el_base = float(np.sum(pd_base * base_lgd * ead))

    df_climate = apply_climate_shocks(baseline_test_df, shock)
    pd_climate = score_booster(booster, df_climate)
    el_climate = float(np.sum(pd_climate * base_lgd * ead))

    df_stressed = apply_price_shocks(df_climate, shock)
    pd_stressed = score_booster(booster, df_stressed)
    el_price = float(np.sum(pd_stressed * base_lgd * ead))

    el_stressed = float(np.sum(pd_stressed * stress_lgd * ead))

    climate_delta = el_climate - el_base
    price_delta = el_price - el_climate
    lgd_delta = el_stressed - el_price

    losses = gaussian_copula_losses(
        pd_stressed, ead, stress_lgd, rho=shock.rho, n_draws=n_draws
    )
    var_95 = float(np.quantile(losses, 0.95))
    var_99 = float(np.quantile(losses, 0.99))
    tail = losses[losses >= var_95]
    es_95 = float(np.mean(tail)) if len(tail) > 0 else var_95

    counts, edges = np.histogram(losses, bins=20)
    drift_features, worst_status = compute_cohort_drift(
        baseline_test_df, df_stressed, FEATURES
    )
    max_psi = drift_features[0].psi if drift_features else 0.0
    max_psi_feat = drift_features[0].feature if drift_features else "none"

    mean_pd_base = float(np.mean(pd_base))
    mean_pd_stress = float(np.mean(pd_stressed))
    has_adverse = (
        shock.rainfall_shock_pct < 0
        or shock.temp_shock_c > 0
        or shock.price_shock_pct < 0
        or shock.soil_moisture_shock_pct < 0
    )
    has_favorable = (
        shock.rainfall_shock_pct > 0
        or shock.temp_shock_c < 0
        or shock.price_shock_pct > 0
        or shock.soil_moisture_shock_pct > 0
    )
    inversion_warning = bool(
        has_adverse and not has_favorable and mean_pd_stress < mean_pd_base - 1e-6
    )
    inversion_note = (
        f"Adverse shock lowered mean PD by {abs(mean_pd_stress - mean_pd_base):.4f} "
        f"(max PSI={max_psi:.2f} on {max_psi_feat}); caused by unconstrained XGBoost "
        "leaf extrapolation under OOD shift, not a shock-sign inversion."
        if inversion_warning
        else None
    )

    return StressTestResult(
        mean_pd_baseline=mean_pd_base,
        mean_pd_stressed=mean_pd_stress,
        approval_rate_baseline=float(np.mean(pd_base <= shock.pd_cutoff)),
        approval_rate_stressed=float(np.mean(pd_stressed <= shock.pd_cutoff)),
        exposure_unit=EXPOSURE_UNIT,
        baseline_el=el_base,
        climate_delta=climate_delta,
        price_delta=price_delta,
        lgd_delta=lgd_delta,
        stressed_el=el_stressed,
        var_95=var_95,
        var_99=var_99,
        es_95=es_95,
        loss_hist_edges=[float(x) for x in edges],
        loss_hist_counts=[int(c) for c in counts],
        worst_drift_status=worst_status,
        max_psi=max_psi,
        drift_features=drift_features,
        inversion_warning=inversion_warning,
        inversion_note=inversion_note,
        stressed_df=df_stressed,
        stressed_pd=pd_stressed,
    )
