"""Invariant tests for ood.py, stress.py, shap_audit.py, and recourse.py."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from xgboost import Booster

from agroscore_mrm.config import settings
from agroscore_mrm.engine.ood import OODDetector
from agroscore_mrm.engine.paper_adapter import (
    FEATURES,
    IMMUTABLE_FEATURES,
    MUTABLE_FEATURES,
    recompute_derived_features,
)
from agroscore_mrm.engine.recourse import MUTABLE_SPECS, find_counterfactual_recourse
from agroscore_mrm.engine.shap_audit import (
    compare_shap_rankings,
    compute_treeshap_matrix,
)
from agroscore_mrm.engine.stress import (
    CANONICAL_SCENARIOS,
    ShockVector,
    run_stress_test,
)


@pytest.fixture(scope="module")
def frozen_assets() -> tuple[pd.DataFrame, pd.DataFrame, Booster]:
    cohort = pd.read_parquet(settings.artifacts_dir / "baseline_cohort.parquet")
    train_df = cohort[cohort["split"] == "train"].reset_index(drop=True)
    test_df = cohort[cohort["split"] == "test"].reset_index(drop=True)
    booster = Booster()
    booster.load_model(str(settings.artifacts_dir / "baseline_xgb.ubj"))
    return train_df, test_df, booster


def test_ood_train_only_fit_and_outlier_flag(
    frozen_assets: tuple[pd.DataFrame, pd.DataFrame, Booster],
) -> None:
    train_df, test_df, _ = frozen_assets
    detector = OODDetector().fit(train_df, FEATURES)
    res = detector.score(test_df.iloc[:10].copy(), FEATURES)
    assert res.pca_2d.shape == (10, 2)

    extreme = test_df.iloc[[0]].copy()
    extreme["debt_to_income"] = 10.0
    extreme["drought_risk"] = 10.0
    extreme_res = detector.score(extreme, FEATURES)
    assert bool(extreme_res.is_ood[0]) is True


def test_stress_test_invariants(
    frozen_assets: tuple[pd.DataFrame, pd.DataFrame, Booster],
) -> None:
    _, test_df, booster = frozen_assets
    res = run_stress_test(booster, test_df, CANONICAL_SCENARIOS["severe_drought"])

    reconstructed = res.baseline_el + res.climate_delta + res.price_delta + res.lgd_delta
    assert reconstructed == pytest.approx(res.stressed_el, abs=1e-6)
    assert res.var_99 >= res.var_95
    assert res.es_95 >= res.var_95
    assert np.all(np.isfinite(res.stressed_pd))

    recomputed = recompute_derived_features(res.stressed_df)
    assert np.allclose(
        res.stressed_df["climate_debt_stress"].to_numpy(),
        recomputed["climate_debt_stress"].to_numpy(),
        atol=1e-9,
    )


def test_shap_audit_identical_cohort(
    frozen_assets: tuple[pd.DataFrame, pd.DataFrame, Booster],
) -> None:
    _, test_df, booster = frozen_assets
    shap_mat = compute_treeshap_matrix(booster, test_df.iloc[:200])
    report = compare_shap_rankings(shap_mat, shap_mat)
    assert report.spearman_rho == pytest.approx(1.0, abs=1e-9)
    assert report.kendall_tau == pytest.approx(1.0, abs=1e-9)
    assert report.top5_jaccard == pytest.approx(1.0, abs=1e-9)


def test_recourse_immutability_directionality_and_coupling(
    frozen_assets: tuple[pd.DataFrame, pd.DataFrame, Booster],
) -> None:
    _, test_df, booster = frozen_assets
    preds = pd.read_parquet(settings.artifacts_dir / "baseline_preds.parquet")
    rejected_idx = preds.index[preds["y_prob"] > 0.30].tolist()[:2]
    assert len(rejected_idx) >= 1

    for idx in rejected_idx:
        profile = test_df.iloc[idx]
        res = find_counterfactual_recourse(booster, profile, pd_cutoff=0.20)
        for feat in IMMUTABLE_FEATURES:
            assert res.after[feat] == pytest.approx(res.before[feat], abs=1e-12)
        for chg in res.changes:
            assert chg.feature in MUTABLE_FEATURES
            direction, lo, hi, _, _ = MUTABLE_SPECS[chg.feature]
            if direction == "dec":
                eff_lo = min(chg.before, max(lo, 0.5 * chg.before))
                assert eff_lo - 1e-9 <= chg.after <= chg.before
            else:
                assert chg.before <= chg.after <= hi
        if res.feasible:
            assert res.achieved_pd <= 0.20


def test_stress_inversion_warning_flags(
    frozen_assets: tuple[pd.DataFrame, pd.DataFrame, Booster],
) -> None:
    _, test_df, booster = frozen_assets
    sev = run_stress_test(booster, test_df, CANONICAL_SCENARIOS["severe_drought"])
    assert sev.inversion_warning is True
    assert sev.inversion_note is not None

    base = run_stress_test(booster, test_df, CANONICAL_SCENARIOS["baseline"])
    assert base.inversion_warning is False
    assert base.inversion_note is None

    mixed = run_stress_test(
        booster,
        test_df,
        ShockVector(rainfall_shock_pct=-30.0, temp_shock_c=-1.0),
    )
    assert mixed.inversion_warning is False
