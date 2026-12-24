"""Unit tests for drift.py (PSI, KS, normalized Wasserstein)."""

from __future__ import annotations

import numpy as np
import pytest

from agroscore_mrm.engine.drift import classify_psi, compute_feature_drift


def test_identical_distributions_zero_drift() -> None:
    rng = np.random.default_rng(42)
    p = rng.normal(0.0, 1.0, 1000)
    res = compute_feature_drift("test_feat", p, p)
    assert res.psi == pytest.approx(0.0, abs=1e-9)
    assert res.psi >= 0.0
    assert res.status == "PASS"
    assert res.ks_stat == pytest.approx(0.0, abs=1e-9)
    assert res.ks_pvalue == pytest.approx(1.0, abs=1e-9)
    assert res.wasserstein_norm == pytest.approx(0.0, abs=1e-9)


def test_discrete_tied_quantiles_handled_cleanly() -> None:
    p = np.array([0.0] * 700 + [1.0] * 300)
    q = np.array([0.0] * 300 + [1.0] * 700)
    res = compute_feature_drift("binary_feat", p, q)
    assert np.isfinite(res.psi)
    assert res.psi > 0.25
    assert res.status == "BREACH"


def test_classify_psi_bands() -> None:
    assert classify_psi(0.05) == "PASS"
    assert classify_psi(0.10) == "WATCH"
    assert classify_psi(0.249) == "WATCH"
    assert classify_psi(0.25) == "BREACH"
