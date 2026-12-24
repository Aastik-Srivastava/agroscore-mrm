"""Out-of-distribution (OOD) Mahalanobis detector with train-only Ledoit-Wolf fit."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.covariance import LedoitWolf
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

from agroscore_mrm.config import OOD_MAHALANOBIS_QUANTILE


@dataclass(frozen=True)
class OODScoreResult:
    """OOD scoring output for a cohort."""

    distances: np.ndarray
    is_ood: np.ndarray
    threshold: float
    ood_rate: float
    pca_2d: np.ndarray


class OODDetector:
    """Train-only StandardScaler + LedoitWolf Mahalanobis + 2D PCA boundary detector."""

    def __init__(self, quantile: float = OOD_MAHALANOBIS_QUANTILE) -> None:
        self.quantile = quantile
        self.scaler = StandardScaler()
        self.cov = LedoitWolf()
        self.pca = PCA(n_components=2, random_state=20260916)
        self.threshold: float = 0.0
        self._fitted = False

    def fit(self, train_df: pd.DataFrame, features: list[str] | tuple[str, ...]) -> OODDetector:
        """Fit scaler, Ledoit-Wolf precision, and 2D PCA strictly on the train split."""
        x_train = self.scaler.fit_transform(train_df[list(features)].to_numpy(dtype=float))
        self.cov.fit(x_train)
        self.pca.fit(x_train)
        train_dists = np.sqrt(np.maximum(self.cov.mahalanobis(x_train), 0.0))
        self.threshold = float(np.quantile(train_dists, self.quantile))
        self._fitted = True
        return self

    def score(self, df: pd.DataFrame, features: list[str] | tuple[str, ...]) -> OODScoreResult:
        """Score a cohort against the train-fitted Mahalanobis threshold."""
        if not self._fitted:
            raise RuntimeError("OODDetector must be fit() on train_df before score().")
        x = self.scaler.transform(df[list(features)].to_numpy(dtype=float))
        dists = np.sqrt(np.maximum(self.cov.mahalanobis(x), 0.0))
        is_ood = dists > self.threshold
        pca_2d = self.pca.transform(x)
        return OODScoreResult(
            distances=dists,
            is_ood=is_ood,
            threshold=self.threshold,
            ood_rate=float(is_ood.mean()),
            pca_2d=pca_2d,
        )
