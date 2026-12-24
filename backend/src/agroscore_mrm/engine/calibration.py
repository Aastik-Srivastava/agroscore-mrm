"""Pure deterministic calibration metrics and reliability table."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.metrics import brier_score_loss, log_loss

from agroscore_mrm.engine.paper_adapter import expected_calibration_error


@dataclass(frozen=True)
class ReliabilityBin:
    """Single bin of a reliability diagram."""

    bin_low: float
    bin_high: float
    mean_pred: float
    empirical_rate: float
    count: int


@dataclass(frozen=True)
class CalibrationReport:
    """Full calibration summary for a scored cohort."""

    brier_score: float
    brier_skill_score: float
    log_loss: float
    ece_10: float
    observed_rate: float
    expected_rate: float
    oe_ratio: float
    reliability_bins: list[ReliabilityBin]


def compute_calibration_report(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    *,
    n_bins: int = 10,
) -> CalibrationReport:
    """Compute Brier, BSS, Log-Loss, ECE-10, O/E ratio, and reliability bins."""
    y = np.asarray(y_true, dtype=int)
    p = np.clip(np.asarray(y_prob, dtype=float), 1e-6, 1.0 - 1e-6)

    brier = float(brier_score_loss(y, p))
    obs_rate = float(y.mean())
    exp_rate = float(p.mean())
    ref_brier = float(brier_score_loss(y, np.full_like(p, obs_rate)))
    bss = 1.0 - (brier / ref_brier) if ref_brier > 0.0 else 0.0
    ll = float(log_loss(y, p, labels=[0, 1]))
    ece = expected_calibration_error(y, p, bins=n_bins)
    oe_ratio = obs_rate / max(exp_rate, 1e-9)

    edges = np.linspace(0.0, 1.0, n_bins + 1)
    membership = np.clip(np.digitize(p, edges[1:-1], right=False), 0, n_bins - 1)
    bins: list[ReliabilityBin] = []
    for b in range(n_bins):
        mask = membership == b
        cnt = int(mask.sum())
        if cnt > 0:
            bins.append(
                ReliabilityBin(
                    bin_low=float(edges[b]),
                    bin_high=float(edges[b + 1]),
                    mean_pred=float(p[mask].mean()),
                    empirical_rate=float(y[mask].mean()),
                    count=cnt,
                )
            )
        else:
            bins.append(
                ReliabilityBin(
                    bin_low=float(edges[b]),
                    bin_high=float(edges[b + 1]),
                    mean_pred=float((edges[b] + edges[b + 1]) / 2.0),
                    empirical_rate=0.0,
                    count=0,
                )
            )

    return CalibrationReport(
        brier_score=brier,
        brier_skill_score=bss,
        log_loss=ll,
        ece_10=ece,
        observed_rate=obs_rate,
        expected_rate=exp_rate,
        oe_ratio=oe_ratio,
        reliability_bins=bins,
    )
