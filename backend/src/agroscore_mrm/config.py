"""Configuration and domain constants for AgroScore MRM."""

from __future__ import annotations

from pathlib import Path
from typing import Final

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repository / backend roots
_PACKAGE_DIR: Final[Path] = Path(__file__).resolve().parent
BACKEND_DIR: Final[Path] = _PACKAGE_DIR.parent.parent
REPO_ROOT: Final[Path] = BACKEND_DIR.parent

# Five monitored Indian agricultural districts -> paper REGIONS mapping
DISTRICT_TO_REGION: Final[dict[str, str]] = {
    "Lucknow": "UP",
    "Ludhiana": "Punjab",
    "Nashik": "Maharashtra",
    "Sehore": "MP",
    "Davanagere": "Karnataka",
}

DISTRICT_COORDINATES: Final[dict[str, tuple[float, float]]] = {
    "Lucknow": (26.8467, 80.9462),
    "Ludhiana": (30.9010, 75.8573),
    "Nashik": (19.9975, 73.7898),
    "Sehore": (23.2032, 77.0844),
    "Davanagere": (14.4644, 75.9218),
}

# Two distinct drift domains:
# 1. Live telemetry (Open-Meteo ERA5 10-year baseline + Agmarknet) is monitored in its
#    own physical units / anomaly z-scores.
# 2. Standardized z-score shocks drive synthetic cohort perturbations in paper feature space.
# Never compare raw INR prices or raw m3/m3 moisture directly against synthetic FEATURES.
ERA5_BASELINE_START: Final[str] = "2015-01-01"
ERA5_BASELINE_END: Final[str] = "2024-12-31"

# Governance thresholds
PSI_WATCH_THRESHOLD: Final[float] = 0.10
PSI_BREACH_THRESHOLD: Final[float] = 0.25
ECE_WATCH_THRESHOLD: Final[float] = 0.03
ECE_BREACH_THRESHOLD: Final[float] = 0.06
OOD_MAHALANOBIS_QUANTILE: Final[float] = 0.99


class Settings(BaseSettings):
    """Runtime settings loaded from environment / .env."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_gov_api_key: str = Field(default="", alias="DATA_GOV_API_KEY")
    open_meteo_enabled: bool = Field(default=True, alias="OPEN_METEO_ENABLED")
    duckdb_path: Path = Field(
        default=BACKEND_DIR / "data" / "cache.duckdb",
        alias="DUCKDB_PATH",
    )
    frontend_origins: str = Field(
        default="http://localhost:5173",
        alias="FRONTEND_ORIGINS",
    )

    artifacts_dir: Path = BACKEND_DIR / "artifacts"
    paper_results_dir: Path = BACKEND_DIR / "artifacts" / "paper_results"
    snapshots_dir: Path = BACKEND_DIR / "data" / "snapshots"


settings = Settings()
