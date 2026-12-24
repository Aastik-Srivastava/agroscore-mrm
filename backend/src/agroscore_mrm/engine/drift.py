"""Pure deterministic distribution-drift metrics (PSI, KS, normalized Wasserstein)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, wasserstein_distance

from agroscore_mrm.config import PSI_BREACH_THRESHOLD, PSI_WATCH_THRESHOLD

DriftStatus = Literal["PASS", "WATCH", "BREACH"]


def classify_psi(psi: float) -> DriftStatus:
    """Classify PSI into PASS (<0.10), WATCH (0.10 to <0.25), or BREACH (>=0.25)."""
    if psi >= PSI_BREACH_THRESHOLD:
        return "BREACH"
    if psi >= PSI_WATCH_THRESHOLD:
        return "WATCH"
    return "PASS"


@dataclass(frozen=True)
class FeatureDriftResult:
    """Drift diagnostics for a single feature."""

    feature: str
    psi: float
    status: DriftStatus
    ks_stat: float
    ks_pvalue: float
    wasserstein_norm: float
    bin_edges: list[float]
    p_bins: list[float]
    q_bins: list[float]
    psi_bins: list[float]


def compute_psi(
    baseline: np.ndarray,
    current: np.ndarray,
    *,
    n_bins: int = 10,
    eps: float = 1e-6,
) -> tuple[float, list[float], list[float], list[float], list[float]]:
    """Compute PSI with K=10 baseline quantile bins, handling tied edges cleanly."""
    p = np.asarray(baseline, dtype=float)
    q = np.asarray(current, dtype=float)
    p = p[np.isfinite(p)]
    q = q[np.isfinite(q)]
    if len(p) == 0 or len(q) == 0:
        return 0.0, [0.0, 1.0], [1.0], [1.0], [0.0]

    quantiles = np.linspace(0.0, 1.0, n_bins + 1)
    edges = np.unique(np.quantile(p, quantiles))
    if len(edges) < 2:
        val = float(edges[0]) if len(edges) == 1 else 0.0
        return 0.0, [val - 0.5, val + 0.5], [1.0], [1.0], [0.0]

    edges[0] = -np.inf
    edges[-1] = np.inf

    p_counts, _ = np.histogram(p, bins=edges)
    q_counts, _ = np.histogram(q, bins=edges)

    p_props = p_counts / max(len(p), 1)
    q_props = q_counts / max(len(q), 1)

    p_smooth = np.clip(p_props, eps, None)
    q_smooth = np.clip(q_props, eps, None)
    p_smooth = p_smooth / p_smooth.sum()
    q_smooth = q_smooth / q_smooth.sum()

    psi_bins = (q_smooth - p_smooth) * np.log(q_smooth / p_smooth)
    total_psi = float(np.sum(psi_bins))

    finite_edges = [
        float(p.min()) if np.isneginf(e) else (float(p.max()) if np.isposinf(e) else float(e))
        for e in edges
    ]
    return (
        max(total_psi, 0.0),
        finite_edges,
        [float(x) for x in p_smooth],
        [float(x) for x in q_smooth],
        [float(x) for x in psi_bins],
    )


def compute_feature_drift(
    feature: str,
    baseline: np.ndarray,
    current: np.ndarray,
) -> FeatureDriftResult:
    """Compute PSI, KS, and IQR-normalized 1D Wasserstein distance for one feature."""
    p = np.asarray(baseline, dtype=float)
    q = np.asarray(current, dtype=float)
    p = p[np.isfinite(p)]
    q = q[np.isfinite(q)]

    psi, edges, p_bins, q_bins, psi_bins = compute_psi(p, q)
    ks_res = ks_2samp(p, q, alternative="two-sided", mode="auto")
    iqr = float(np.quantile(p, 0.75) - np.quantile(p, 0.25))
    w_dist = float(wasserstein_distance(p, q)) / max(iqr, 1e-6)

    return FeatureDriftResult(
        feature=feature,
        psi=psi,
        status=classify_psi(psi),
        ks_stat=float(ks_res.statistic),
        ks_pvalue=float(ks_res.pvalue),
        wasserstein_norm=w_dist,
        bin_edges=edges,
        p_bins=p_bins,
        q_bins=q_bins,
        psi_bins=psi_bins,
    )


def compute_cohort_drift(
    baseline_df: pd.DataFrame,
    current_df: pd.DataFrame,
    features: list[str] | tuple[str, ...],
) -> tuple[list[FeatureDriftResult], DriftStatus]:
    """Compute drift across all features, sorted by PSI descending, with worst status."""
    results = [
        compute_feature_drift(
            feat,
            baseline_df[feat].to_numpy(dtype=float),
            current_df[feat].to_numpy(dtype=float),
        )
        for feat in features
    ]
    results.sort(key=lambda r: r.psi, reverse=True)
    worst: DriftStatus = "PASS"
    for r in results:
        if r.status == "BREACH":
            worst = "BREACH"
            break
        if r.status == "WATCH":
            worst = "WATCH"
    return results, worst
