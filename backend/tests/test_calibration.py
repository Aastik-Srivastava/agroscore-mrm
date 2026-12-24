"""Unit tests for calibration.py."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from agroscore_mrm.engine.calibration import compute_calibration_report

from agroscore_mrm.config import settings


def test_calibration_reproduces_manifest_oot_metrics() -> None:
    preds = pd.read_parquet(settings.artifacts_dir / "baseline_preds.parquet")
    manifest = json.loads((settings.artifacts_dir / "model_manifest.json").read_text())
    report = compute_calibration_report(
        preds["y_true"].to_numpy(),
        preds["y_prob"].to_numpy(),
        n_bins=10,
    )
    assert report.brier_score == pytest.approx(manifest["oot_metrics"]["brier"], abs=1e-4)
    assert report.ece_10 == pytest.approx(manifest["oot_metrics"]["ece_10"], abs=1e-4)
    assert len(report.reliability_bins) == 10


def test_perfectly_calibrated_synthetic_bins() -> None:
    # 100 samples at p=0.10 (10 defaults), 100 samples at p=0.50 (50 defaults)
    y = np.array([1] * 10 + [0] * 90 + [1] * 50 + [0] * 50)
    p = np.array([0.10] * 100 + [0.50] * 100)
    report = compute_calibration_report(y, p, n_bins=10)
    assert report.ece_10 == pytest.approx(0.0, abs=1e-9)
    assert report.oe_ratio == pytest.approx(1.0, abs=1e-9)
