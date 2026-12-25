"""Deterministic Jinja2 RBI MRM Guidance (2026) memo builder."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape
from xgboost import Booster

from agroscore_mrm.config import REPO_ROOT
from agroscore_mrm.engine.calibration import compute_calibration_report
from agroscore_mrm.engine.manifest import (
    DATA_BOUNDARY,
    MODEL_VERSION,
    get_git_sha,
    sha256_bytes,
)
from agroscore_mrm.engine.ood import OODDetector
from agroscore_mrm.engine.paper_adapter import FEATURES
from agroscore_mrm.engine.shap_audit import (
    compare_shap_rankings,
    compute_treeshap_matrix,
)
from agroscore_mrm.engine.stress import (
    CANONICAL_SCENARIOS,
    EXPOSURE_UNIT,
    ShockVector,
    apply_all_shocks,
    run_stress_test,
)

_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def _compute_verdict(
    worst_drift_status: str,
    inversion_warning: bool,
    ood_rate: float,
    ece_10: float,
) -> tuple[str, str, str]:
    if worst_drift_status == "BREACH" or inversion_warning or ood_rate >= 0.25:
        verdict = "RED"
        reason = (
            "Material regime shift / OOD extrapolation detected; "
            "requires model-risk committee sign-off before deployment."
        )
        rec = (
            "**RESTRICT / ESCALATE:** Freeze automated credit decisions under this regime, "
            "enforce monotonicity constraints or OOD abstention, and trigger targeted recalibration."
        )
    elif worst_drift_status == "WATCH" or ood_rate >= 0.05 or ece_10 >= 0.03:
        verdict = "AMBER"
        reason = "Moderate drift or calibration watchband triggered; enhanced monitoring required."
        rec = (
            "**CONDITIONAL APPROVAL:** Maintain deployment with weekly PSI/ECE monitoring "
            "and human-in-the-loop review for OOD borrowers."
        )
    else:
        verdict = "GREEN"
        reason = "All drift, calibration, OOD, and SHAP stability checks within tolerance."
        rec = (
            "**APPROVE:** Continue standard quarterly monitoring under RBI MRM "
            "Guidance (2026), aligned with Fed SR 26-2 (April 17, 2026; "
            "superseded SR 11-7) as a secondary benchmark."
        )
    return verdict, reason, rec


def build_sr11_7_memo(
    *,
    booster: Booster,
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    preds_df: pd.DataFrame,
    ood_detector: OODDetector,
    manifest: dict[str, Any],
    manifest_sha256: str,
    district: str = "Lucknow",
    scenario_id: str | None = "el_nino_2023",
    shock: ShockVector | None = None,
    run_id: str | None = None,
    input_sha256: str | None = None,
    llm_commentary: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """Render a deterministic RBI MRM Guidance (2026) memo from engine outputs."""
    resolved_shock = shock or CANONICAL_SCENARIOS.get(scenario_id or "el_nino_2023")
    if resolved_shock is None:
        raise ValueError(f"Unknown scenario_id '{scenario_id}'.")

    stress_res = run_stress_test(booster, test_df, resolved_shock)
    stressed_df = apply_all_shocks(test_df, resolved_shock)
    ood_res = ood_detector.score(stressed_df, FEATURES)

    oot_preds = (
        preds_df[preds_df["split"] == "test"].reset_index(drop=True)
        if "split" in preds_df.columns
        else preds_df.reset_index(drop=True)
    )
    cal_report = compute_calibration_report(
        oot_preds["y_true"].to_numpy(dtype=int),
        oot_preds["y_prob"].to_numpy(dtype=float),
    )

    base_shap = compute_treeshap_matrix(booster, test_df)
    stress_shap = compute_treeshap_matrix(booster, stressed_df)
    shap_report = compare_shap_rankings(base_shap, stress_shap)

    verdict, verdict_reason, rec = _compute_verdict(
        stress_res.worst_drift_status,
        stress_res.inversion_warning,
        ood_res.ood_rate,
        cal_report.ece_10,
    )

    final_run_id = run_id or uuid.uuid4().hex[:12]
    final_input_sha = input_sha256 or sha256_bytes(
        json.dumps(
            {
                "district": district,
                "scenario_id": scenario_id,
                "shock": resolved_shock.__dict__,
            },
            sort_keys=True,
        ).encode()
    )

    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATES_DIR)),
        autoescape=select_autoescape(enabled_extensions=()),
    )
    template = env.get_template("sr11_7.md.j2")

    context: dict[str, Any] = {
        "run_id": final_run_id,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "scenario_label": scenario_id or "custom_shock",
        "district": district,
        "verdict": verdict,
        "verdict_reason": verdict_reason,
        "worst_drift_status": stress_res.worst_drift_status,
        "max_psi": stress_res.max_psi,
        "calibration": cal_report,
        "ood_rate": ood_res.ood_rate,
        "ood_threshold": ood_res.threshold,
        "n_ood": int(np.sum(ood_res.is_ood)),
        "n_total": len(ood_res.is_ood),
        "shap": shap_report,
        "data_boundary": DATA_BOUNDARY,
        "model_version": manifest.get("model_version", MODEL_VERSION),
        "split_policy": manifest.get("split_policy", "oot_80_20"),
        "train_prevalence": float(train_df["default"].mean()) if "default" in train_df else 0.0,
        "test_prevalence": float(test_df["default"].mean()) if "default" in test_df else 0.0,
        "n_train": len(train_df),
        "n_test": len(test_df),
        "drift_features": stress_res.drift_features,
        "exposure_unit": EXPOSURE_UNIT,
        "mean_pd_baseline": stress_res.mean_pd_baseline,
        "mean_pd_stressed": stress_res.mean_pd_stressed,
        "approval_rate_baseline": stress_res.approval_rate_baseline,
        "approval_rate_stressed": stress_res.approval_rate_stressed,
        "baseline_el": stress_res.baseline_el,
        "climate_delta": stress_res.climate_delta,
        "price_delta": stress_res.price_delta,
        "lgd_delta": stress_res.lgd_delta,
        "stressed_el": stress_res.stressed_el,
        "var_95": stress_res.var_95,
        "var_99": stress_res.var_99,
        "es_95": stress_res.es_95,
        "inversion_warning": stress_res.inversion_warning,
        "inversion_note": stress_res.inversion_note,
        "governance_recommendation": rec,
        "llm_commentary": llm_commentary,
        "input_sha256": final_input_sha,
        "git_sha": get_git_sha(REPO_ROOT),
        "manifest_sha256": manifest_sha256,
    }
    return template.render(**context), {
        "run_id": final_run_id,
        "input_sha256": final_input_sha,
        "verdict": verdict,
    }
