#!/usr/bin/env python3
"""Freeze reproducible baseline cohort, OOT predictions, XGBoost model, and manifest."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import numpy as np
import pandas as pd
from xgboost import DMatrix, XGBClassifier

from agroscore_mrm.config import DISTRICT_TO_REGION, REPO_ROOT, settings
from agroscore_mrm.engine.manifest import DATA_BOUNDARY, MODEL_VERSION, get_git_sha, sha256_file
from agroscore_mrm.engine.paper_adapter import (
    DERIVED_FEATURES,
    FEATURES,
    IMMUTABLE_FEATURES,
    MUTABLE_FEATURES,
    RANDOM_SEED,
    expected_calibration_error,
    generate_oot_cohort,
    metrics,
)


def main() -> None:
    artifacts_dir = settings.artifacts_dir
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    paper_results_dir = settings.paper_results_dir

    primary_regime = "hybrid"
    full_df, train_df, test_df = generate_oot_cohort(
        n=8000,
        seed=RANDOM_SEED,
        outcome_regime=primary_regime,
    )

    cohort_path = artifacts_dir / "baseline_cohort.parquet"
    full_df.to_parquet(cohort_path, index=False)

    model = XGBClassifier(
        n_estimators=300,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_lambda=1.5,
        eval_metric="logloss",
        random_state=RANDOM_SEED,
        n_jobs=-1,
    )
    model.fit(train_df[FEATURES], train_df["default_flag"])

    model_path = artifacts_dir / "baseline_xgb.ubj"
    model.save_model(str(model_path))

    y_test = test_df["default_flag"].to_numpy(dtype=int)
    y_prob = model.predict_proba(test_df[FEATURES])[:, 1]

    booster = model.get_booster()
    shap_contribs = booster.predict(
        DMatrix(test_df[FEATURES], feature_names=FEATURES),
        pred_contribs=True,
    )
    shap_matrix = np.asarray(shap_contribs[:, :-1], dtype=float)
    shap_bias = np.asarray(shap_contribs[:, -1], dtype=float)

    preds_df = pd.DataFrame(
        {
            "farmer_id": test_df["farmer_id"].to_numpy(),
            "region": test_df["region"].to_numpy(),
            "disbursement_date": test_df["disbursement_date"].to_numpy(),
            "y_true": y_test,
            "y_prob": y_prob,
            "shap_bias": shap_bias,
        }
    )
    for idx, feat in enumerate(FEATURES):
        preds_df[f"shap_{feat}"] = shap_matrix[:, idx]

    preds_path = artifacts_dir / "baseline_preds.parquet"
    preds_df.to_parquet(preds_path, index=False)

    oot_metrics = metrics(y_test, y_prob)
    oot_ece = expected_calibration_error(y_test, y_prob, bins=10)

    artifact_hashes = {
        "baseline_cohort.parquet": sha256_file(cohort_path),
        "baseline_preds.parquet": sha256_file(preds_path),
        "baseline_xgb.ubj": sha256_file(model_path),
    }
    paper_hashes = {
        p.name: sha256_file(p)
        for p in sorted(paper_results_dir.iterdir())
        if p.is_file() and p.suffix in {".csv", ".json"}
    }

    manifest = {
        "model_version": MODEL_VERSION,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "random_seed": RANDOM_SEED,
        "n_total": int(len(full_df)),
        "n_train": int(len(train_df)),
        "n_test": int(len(test_df)),
        "train_prevalence": float(train_df["default_flag"].mean()),
        "test_prevalence": float(y_test.mean()),
        "split_type": "oot_80_20",
        "primary_regime": primary_regime,
        "oot_metrics": {**oot_metrics, "ece_10": oot_ece},
        "features": list(FEATURES),
        "mutable_features": list(MUTABLE_FEATURES),
        "derived_features": list(DERIVED_FEATURES),
        "immutable_features": list(IMMUTABLE_FEATURES),
        "district_to_region": DISTRICT_TO_REGION,
        "git_sha": get_git_sha(REPO_ROOT),
        "data_boundary": DATA_BOUNDARY,
        "artifact_sha256": artifact_hashes,
        "paper_results_sha256": paper_hashes,
    }

    manifest_path = artifacts_dir / "model_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {manifest_path} (OOT AUC={oot_metrics['auc_roc']:.4f}, ECE={oot_ece:.4f})")


if __name__ == "__main__":
    main()
