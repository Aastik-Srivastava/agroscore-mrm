"""Exact TreeSHAP audit via XGBoost native pred_contribs=True."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr
from xgboost import Booster, DMatrix

from agroscore_mrm.engine.paper_adapter import FEATURES


@dataclass(frozen=True)
class FeatureRankShift:
    """Per-feature SHAP importance and rank shift between baseline and stressed."""

    feature: str
    baseline_mean_abs_shap: float
    stressed_mean_abs_shap: float
    baseline_rank: int
    stressed_rank: int
    rank_shift: int


@dataclass(frozen=True)
class ShapAuditReport:
    """Rank-conformance summary between baseline and stressed TreeSHAP attributions."""

    spearman_rho: float
    kendall_tau: float
    top5_jaccard: float
    baseline_top5: list[str]
    stressed_top5: list[str]
    rank_table: list[FeatureRankShift]


def compute_treeshap_matrix(booster: Booster, df: pd.DataFrame) -> np.ndarray:
    """Compute exact TreeSHAP values (n_rows, n_features) dropping the trailing bias column."""
    dmat = DMatrix(df[FEATURES], feature_names=FEATURES)
    contribs = booster.predict(dmat, pred_contribs=True)
    return np.asarray(contribs[:, :-1], dtype=float)


def compare_shap_rankings(
    baseline_shap: np.ndarray,
    stressed_shap: np.ndarray,
) -> ShapAuditReport:
    """Compare baseline vs stressed mean(|SHAP|) rankings."""
    base_imp = np.abs(baseline_shap).mean(axis=0)
    strs_imp = np.abs(stressed_shap).mean(axis=0)

    base_series = pd.Series(base_imp, index=FEATURES)
    strs_series = pd.Series(strs_imp, index=FEATURES)

    base_ranks = base_series.rank(method="min", ascending=False).astype(int)
    strs_ranks = strs_series.rank(method="min", ascending=False).astype(int)

    rho_res = spearmanr(base_imp, strs_imp)
    tau_res = kendalltau(base_imp, strs_imp)

    base_top5 = base_series.sort_values(ascending=False).head(5).index.tolist()
    strs_top5 = strs_series.sort_values(ascending=False).head(5).index.tolist()
    inter = len(set(base_top5) & set(strs_top5))
    union = len(set(base_top5) | set(strs_top5))
    jaccard = float(inter / union) if union > 0 else 1.0

    table = [
        FeatureRankShift(
            feature=feat,
            baseline_mean_abs_shap=float(base_series[feat]),
            stressed_mean_abs_shap=float(strs_series[feat]),
            baseline_rank=int(base_ranks[feat]),
            stressed_rank=int(strs_ranks[feat]),
            rank_shift=int(base_ranks[feat] - strs_ranks[feat]),
        )
        for feat in FEATURES
    ]
    table.sort(key=lambda r: r.stressed_rank)

    return ShapAuditReport(
        spearman_rho=float(rho_res.statistic),
        kendall_tau=float(tau_res.statistic),
        top5_jaccard=jaccard,
        baseline_top5=base_top5,
        stressed_top5=strs_top5,
        rank_table=table,
    )
