"""Side-effect-free adapter wrapping vendor_paper/agroscore_reproducible_study.py.

Two distinct drift domains are enforced:
- Live telemetry (Open-Meteo ERA5 2015-01-01..2024-12-31 baseline + Agmarknet)
  is monitored in its own physical units / anomaly z-scores.
- Standardized z-score shocks drive synthetic cohort perturbations in paper
  feature space (`FEATURES`). Raw INR prices or raw m3/m3 moisture are never
  compared directly against synthetic `FEATURES`.
"""

from __future__ import annotations

from typing import Final

import numpy as np
import pandas as pd

from agroscore_mrm.vendor_paper.agroscore_reproducible_study import (
    CLIMATE,
    FARM,
    FEATURES,
    FINANCIAL,
    MACRO,
    OUTCOME_REGIMES,
    RANDOM_SEED,
    REGIONS,
    PDOScore,
    calibration_intercept_slope,
    expected_calibration_error,
    generate_simulation,
    metrics,
)

# Defensible counterfactual recourse feature sets (sum == 28 == len(FEATURES))
MUTABLE_FEATURES: Final[tuple[str, ...]] = (
    "debt_to_income",
    "loan_to_land",
    "credit_utilization",
    "savings_ratio",
    "insurance_coverage",
    "irrigation_access",
    "crop_diversification",
)

DERIVED_FEATURES: Final[tuple[str, ...]] = ("climate_debt_stress",)

IMMUTABLE_FEATURES: Final[tuple[str, ...]] = (
    "farmer_age",
    "education_level",
    "family_size",
    "land_size_log",
    "market_distance_log",
    "prior_default",
    "payment_history",
    "annual_income_log",
    "soil_health",
    "price_volatility",
    "price_trend",
    "drought_risk",
    "soil_moisture",
    "ndvi_current",
    "ndvi_anomaly",
    "rainfall_deviation",
    "temperature_stress",
    "flood_risk",
    "repo_rate",
    "wpi_inflation",
)

assert len(MUTABLE_FEATURES) + len(DERIVED_FEATURES) + len(IMMUTABLE_FEATURES) == len(FEATURES) == 28
assert set(MUTABLE_FEATURES) | set(DERIVED_FEATURES) | set(IMMUTABLE_FEATURES) == set(FEATURES)


def recompute_derived_features(df: pd.DataFrame) -> pd.DataFrame:
    """Recompute derived/coupled features from their parent columns.

    Exact formula from agroscore_reproducible_study.py:
        climate_debt_stress = sqrt(clip(drought_risk * clip(debt_to_income, 0, 1), 0, 1))
                              * (1 + 0.2 * maximum(-ndvi_anomaly, 0))
    """
    out = df.copy()
    drought = out["drought_risk"].to_numpy(dtype=float)
    dti = np.clip(out["debt_to_income"].to_numpy(dtype=float), 0.0, 1.0)
    ndvi_anom = out["ndvi_anomaly"].to_numpy(dtype=float)
    out["climate_debt_stress"] = np.sqrt(np.clip(drought * dti, 0.0, 1.0)) * (
        1.0 + 0.2 * np.maximum(-ndvi_anom, 0.0)
    )
    return out


def generate_oot_cohort(
    n: int = 8000,
    seed: int = RANDOM_SEED,
    outcome_regime: str = "hybrid",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate the sorted synthetic cohort and return (full_df, train_df, test_df) for OOT 80/20."""
    df = generate_simulation(n=n, seed=seed, outcome_regime=outcome_regime)
    cut = int(0.8 * len(df))
    df["split"] = np.where(np.arange(len(df)) < cut, "train", "test")
    train_df = df.iloc[:cut].copy()
    test_df = df.iloc[cut:].copy()
    return df, train_df, test_df


__all__ = [
    "CLIMATE",
    "DERIVED_FEATURES",
    "FARM",
    "FEATURES",
    "FINANCIAL",
    "IMMUTABLE_FEATURES",
    "MACRO",
    "MUTABLE_FEATURES",
    "OUTCOME_REGIMES",
    "RANDOM_SEED",
    "REGIONS",
    "PDOScore",
    "calibration_intercept_slope",
    "expected_calibration_error",
    "generate_oot_cohort",
    "generate_simulation",
    "metrics",
    "recompute_derived_features",
]
