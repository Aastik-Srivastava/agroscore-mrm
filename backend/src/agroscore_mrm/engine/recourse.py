"""Bounded counterfactual recourse engine over the 7 mutable features only."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
import pandas as pd
from xgboost import Booster, DMatrix

from agroscore_mrm.engine.paper_adapter import (
    FEATURES,
    MUTABLE_FEATURES,
    recompute_derived_features,
)

# (direction, low, high, is_binary, scale_for_l1_cost)
MUTABLE_SPECS: Final[dict[str, tuple[Literal["dec", "inc"], float, float, bool, float]]] = {
    "debt_to_income": ("dec", 0.15, 1.5, False, 0.35),
    "loan_to_land": ("dec", 0.0, 3.0, False, 0.25),
    "credit_utilization": ("dec", 0.0, 1.0, False, 0.35),
    "savings_ratio": ("inc", 0.0, 0.6, False, 0.25),
    "insurance_coverage": ("inc", 0.0, 1.0, True, 0.50),
    "irrigation_access": ("inc", 0.0, 1.0, True, 0.50),
    "crop_diversification": ("inc", 0.0, 1.0, False, 0.35),
}


@dataclass(frozen=True)
class FeatureChange:
    """Single actionable change in a counterfactual recourse plan."""

    feature: str
    before: float
    after: float
    delta: float


@dataclass(frozen=True)
class RecourseResult:
    """Counterfactual recourse output."""

    feasible: bool
    initial_pd: float
    achieved_pd: float
    pd_cutoff: float
    total_cost: float
    changes: list[FeatureChange]
    before: dict[str, float]
    after: dict[str, float]


def _score_rows(booster: Booster, df: pd.DataFrame) -> np.ndarray:
    dmat = DMatrix(df[FEATURES], feature_names=FEATURES)
    return np.asarray(booster.predict(dmat), dtype=float)


def _l1_cost(orig: pd.Series, cand: pd.Series) -> float:
    cost = 0.0
    for feat in MUTABLE_FEATURES:
        _, _, _, _, scale = MUTABLE_SPECS[feat]
        cost += abs(float(cand[feat]) - float(orig[feat])) / scale
    return float(cost)


def find_counterfactual_recourse(
    booster: Booster,
    profile: pd.Series,
    *,
    pd_cutoff: float = 0.20,
    max_steps: int = 8,
    beam_width: int = 12,
) -> RecourseResult:
    """Find minimal-cost feasible recourse over the 7 mutable features only."""
    orig_df = recompute_derived_features(pd.DataFrame([profile]))
    orig_row = orig_df.iloc[0]
    initial_pd = float(_score_rows(booster, orig_df)[0])

    before_dict = {f: float(orig_row[f]) for f in FEATURES}
    if initial_pd <= pd_cutoff:
        return RecourseResult(
            feasible=True,
            initial_pd=initial_pd,
            achieved_pd=initial_pd,
            pd_cutoff=pd_cutoff,
            total_cost=0.0,
            changes=[],
            before=before_dict,
            after=before_dict,
        )

    # Beam search: list of (row_series, cost, pd_val)
    beam: list[tuple[pd.Series, float, float]] = [(orig_row.copy(), 0.0, initial_pd)]
    best_feasible: tuple[pd.Series, float, float] | None = None
    best_infeasible: tuple[pd.Series, float, float] = beam[0]

    for _ in range(max_steps):
        candidates: list[pd.Series] = []
        for row, _, _ in beam:
            for feat in MUTABLE_FEATURES:
                direction, lo, hi, is_binary, _ = MUTABLE_SPECS[feat]
                cur = float(row[feat])
                if is_binary:
                    if direction == "inc" and cur < 1.0:
                        nxt = row.copy()
                        nxt[feat] = 1.0
                        candidates.append(nxt)
                else:
                    step = (hi - lo) * 0.15
                    if direction == "dec":
                        orig_val = float(orig_row[feat])
                        eff_lo = min(orig_val, max(lo, 0.5 * orig_val))
                        new_val = max(eff_lo, cur - step)
                    else:
                        new_val = min(hi, cur + step)
                    if abs(new_val - cur) > 1e-6:
                        nxt = row.copy()
                        nxt[feat] = new_val
                        candidates.append(nxt)

        if not candidates:
            break

        cand_df = recompute_derived_features(pd.DataFrame(candidates).reset_index(drop=True))
        pds = _score_rows(booster, cand_df)

        scored: list[tuple[pd.Series, float, float]] = []
        for idx in range(len(cand_df)):
            crow = cand_df.iloc[idx]
            cpd = float(pds[idx])
            ccost = _l1_cost(orig_row, crow)
            if cpd <= pd_cutoff and (best_feasible is None or ccost < best_feasible[1]):
                best_feasible = (crow, ccost, cpd)
            if cpd < best_infeasible[2]:
                best_infeasible = (crow, ccost, cpd)
            scored.append((crow, ccost, cpd))

        if best_feasible is not None:
            break

        # Keep top beam_width by lowest PD, tie-broken by lowest cost
        scored.sort(key=lambda item: (item[2], item[1]))
        beam = scored[:beam_width]

    chosen_row, chosen_cost, chosen_pd = best_feasible if best_feasible else best_infeasible
    after_dict = {f: float(chosen_row[f]) for f in FEATURES}
    changes = [
        FeatureChange(
            feature=feat,
            before=float(orig_row[feat]),
            after=float(chosen_row[feat]),
            delta=float(chosen_row[feat]) - float(orig_row[feat]),
        )
        for feat in MUTABLE_FEATURES
        if abs(float(chosen_row[feat]) - float(orig_row[feat])) > 1e-6
    ]

    return RecourseResult(
        feasible=best_feasible is not None,
        initial_pd=initial_pd,
        achieved_pd=chosen_pd,
        pd_cutoff=pd_cutoff,
        total_cost=chosen_cost,
        changes=changes,
        before=before_dict,
        after=after_dict,
    )
