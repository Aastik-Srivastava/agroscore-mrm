# AgroScore MRM

**Climate-Aware Credit Model Risk & Regime-Shift Governance Workbench.**  
An evidence-first risk workstation with an MCP v2 audit server for model-risk review.

## Architecture

```text
+-------------------+     +------------------+     +----------------------+
| Live Telemetry    | --> | DuckDB / Parquet | --> | Deterministic Engine |
+-------------------+     +------------------+     +----------------------+
                                                        |
                                                        v
                                               +------------------+
                                               | FastAPI + MCP v2 |
                                               +------------------+
                                                        |
                                                        v
                                               +------------------+
                                               | React / ECharts  |
                                               +------------------+
```

## Data Provenance & Honesty Boundary

| Data | Provenance | Boundary |
| --- | --- | --- |
| Weather and climate | [Open-Meteo](https://open-meteo.com/) ERA5/archive and forecast observations, attributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); NASA POWER is a secondary agroclimatology check. | Real physical telemetry, reported in its own units and compared with saved seasonal normals. |
| Wholesale market prices | `data.gov.in` Agmarknet API or a local Agmarknet Parquet snapshot. | If the API key or populated snapshot is unavailable, the feed remains empty and reports a `fallback_reason`; the application does not invent prices. |
| Credit outcomes | Synthetic out-of-time borrower cohort and frozen model artifacts derived from `AgroScore_Research_Paper` (Zenodo DOI [10.5281/zenodo.25302834](https://doi.org/10.5281/zenodo.25302834)). | Borrower features, default labels, and portfolio loss outputs are synthetic paper-benchmark data, not a bank loan book or real borrower outcomes. |

Weather and market telemetry are not joined to synthetic borrower records to imply observed lending outcomes. Model-risk findings below describe the frozen synthetic cohort and deterministic engine only.

## Regulatory Framing

The primary reference is the Reserve Bank of India's [Guidance on Regulatory Principles for Model Risk Management, 2026](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=64113), issued December 3, 2026. It explicitly addresses models employing AI. The secondary global benchmark is [Fed SR 26-2](https://www.federalreserve.gov/supervisionreg/srletters/SR2602.htm), issued April 17, 2026, which superseded SR 11-7. This synthetic research/demo is not a compliance attestation or an assessment of an RBI-regulated entity.

## Verified Findings

Verified from the repository's frozen manifest and deterministic engine outputs. Loss figures are in `normalized_exposure_units`.

| Measure | Verified output |
| --- | --- |
| OOT split | `oot_80_20`; train/test `6,400 / 1,600` |
| Train prevalence → test prevalence | `13.03% → 16.50%` |
| OOT discrimination and calibration | AUC-ROC `0.6690`; Brier `0.1308`; ECE-10 `0.0521` |
| Baseline portfolio loss | EL `104.27`; VaR₉₅ `211.69`; ES₉₅ `263.22` |
| Severe drought portfolio loss | EL `117.43`; VaR₉₅ `247.57`; VaR₉₉ `347.87`; ES₉₅ `306.65` |
| Severe drought diagnostics | Max PSI `8.28`; OOD share `5.88%`; SHAP Spearman ρ `0.9048`; Top-5 Jaccard `0.67` |

The severe-drought run sets `inversion_warning=True`: despite the adverse shock, mean PD falls by `0.0066`. The engine flags this as non-monotonic XGBoost leaf extrapolation under OOD shift, not as evidence that the shock sign was reversed.

## Quickstart

Run each development service in a separate terminal from the repository root:

```bash
make setup
make dev-api
make dev-web
make dev-mcp
```

The API is available at `http://localhost:8000`; the Vite application is available at `http://localhost:5173`. To refresh saved inputs or regenerate static replay data, use `make snapshots` and `make export-replay`.

## Live and Static Replay

- **Live** calls a locally running FastAPI service for deterministic engine results and weather/Agmarknet feeds. Weather and Agmarknet may use saved Parquet fallbacks, which are marked in response provenance.
- **Static Replay** loads the pre-exported `ApiResponse` JSON files from `frontend/public/replay/`. It requires no API process or backend cold start. The Netlify demo is Replay-only and does not execute requests against a live backend. Build with `VITE_REPLAY_ONLY=true`; the Netlify configuration sets this for deployment.

Run `make export-replay` after updating the frozen model artifacts, paper results, or saved telemetry snapshots. The exporter uses the engine and local artifacts, and keeps missing Agmarknet data explicitly empty.

## MCP v2

For MCP Inspector, run from the repository root:

```bash
make dev-mcp
```

For Claude Desktop or Cursor, add an MCP server entry to `claude_desktop_config.json` or `.cursor/mcp.json`. Replace the path with the absolute path to this clone's `backend` directory:

```json
{
  "mcpServers": {
    "agroscore-mrm": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/absolute/path/to/agroscore-mrm/backend",
        "python",
        "-m",
        "agroscore_mrm.mcp_server.server"
      ]
    }
  }
}
```

The server uses stdio for desktop clients and also supports the configured MCP development workflow. See [docs/mcp_setup.md](docs/mcp_setup.md) for setup details.

## Engineering Highlights

- Archive + Forecast seam handling; soil moisture remains ERA5-only.
- Train-fitted Ledoit-Wolf covariance for Mahalanobis OOD diagnostics.
- Seeded single-factor Gaussian copula simulation for VaR and ES₉₅.
- Deterministic Jinja2 memo and verdict framed primarily around RBI MRM Guidance (2026), aligned with Fed SR 26-2 (April 17, 2026; superseded SR 11-7) as a secondary global benchmark. Optional LLM commentary is separate, non-authoritative, and disabled by default.
- Native UBJSON XGBoost model artifact (`baseline_xgb.ubj`).
- MCP Python SDK `2.4.1` locked; server tools and resources tested with the in-memory MCP `Client`.
- FastAPI and MCP adapters share one deterministic engine.
