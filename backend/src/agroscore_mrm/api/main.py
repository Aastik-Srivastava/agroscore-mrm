"""FastAPI application entrypoint with lifespan warmup, CORS, and structured error handlers."""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from xgboost import Booster

from agroscore_mrm.config import settings
from agroscore_mrm.engine.manifest import sha256_file
from agroscore_mrm.engine.ood import OODDetector
from agroscore_mrm.engine.paper_adapter import FEATURES
from agroscore_mrm.schemas import ErrorResponse
from agroscore_mrm.storage import TelemetryStore


def _parse_cors_origins() -> list[str]:
    raw = os.getenv("FRONTEND_ORIGINS", "http://localhost:5173")
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    return origins or ["http://localhost:5173"]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load frozen artifacts, XGBoost booster, and train-fitted OOD detector once."""
    artifacts_dir: Path = settings.artifacts_dir
    cohort_path = artifacts_dir / "baseline_cohort.parquet"
    preds_path = artifacts_dir / "baseline_preds.parquet"
    manifest_path = artifacts_dir / "model_manifest.json"
    booster_path = artifacts_dir / "baseline_xgb.ubj"

    cohort_df = pd.read_parquet(cohort_path)
    preds_df = pd.read_parquet(preds_path)
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_sha256 = sha256_file(manifest_path)

    booster = Booster()
    booster.load_model(str(booster_path))

    train_df = cohort_df[cohort_df["split"] == "train"].reset_index(drop=True)
    test_df = cohort_df[cohort_df["split"] == "test"].reset_index(drop=True)

    ood_detector = OODDetector().fit(train_df, FEATURES)
    baseline_ood = ood_detector.score(test_df, FEATURES)

    db_path = getattr(app.state, "db_path_override", None) or settings.duckdb_path
    store = TelemetryStore(db_path=Path(db_path))

    app.state.cohort_df = cohort_df
    app.state.train_df = train_df
    app.state.test_df = test_df
    app.state.preds_df = preds_df
    app.state.manifest = manifest
    app.state.manifest_sha256 = manifest_sha256
    app.state.booster = booster
    app.state.ood_detector = ood_detector
    app.state.baseline_ood = baseline_ood
    app.state.store = store
    yield


def create_app(db_path: Path | None = None) -> FastAPI:
    """Create and configure the AgroScore MRM FastAPI application."""
    app = FastAPI(
        title="AgroScore MRM API",
        version="0.1.0",
        lifespan=lifespan,
    )
    if db_path is not None:
        app.state.db_path_override = db_path

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_parse_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(
        _request: Request, exc: HTTPException
    ) -> JSONResponse:
        body = ErrorResponse(
            detail=str(exc.detail),
            status_code=exc.status_code,
            error_type="http_error",
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        body = ErrorResponse(
            detail=f"Validation error: {exc.errors()[0].get('msg', 'invalid input')}"
            if exc.errors()
            else "Validation error",
            status_code=422,
            error_type="validation_error",
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        _request: Request, _exc: Exception
    ) -> JSONResponse:
        body = ErrorResponse(
            detail="Internal server error",
            status_code=500,
            error_type="internal_error",
        )
        return JSONResponse(status_code=500, content=body.model_dump())

    from agroscore_mrm.api.routes import router

    app.include_router(router, prefix="/api/v1")
    return app


app = create_app()
