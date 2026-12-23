# AgroScore MRM — Project Rules & Invariants

## 1. Mission & Honesty Boundary
- **Mission:** Model Risk & Regime-Shift Governance Workbench wrapping `vendor_paper/` (`AgroScore_Research_Paper`).
- **Real live telemetry:** Open-Meteo ERA5/Forecast, NASA POWER fallback, `data.gov.in` Agmarknet.
- **Synthetic benchmark:** Borrower cohort & default labels.
- **Strict Honesty:** Always surface `data_boundary` in API metadata and UI; never fabricate bank default data.

## 2. Environment (macOS M1, 8 GB RAM)
- Use `uv` in `backend/` and `pnpm` in `frontend/`.
- **NO Docker, NO Postgres, NO Redis.**
- Use DuckDB + Parquet snapshots and vectorized NumPy/SciPy.

## 3. Architecture Invariant
- **ONE deterministic quant core** in `backend/src/agroscore_mrm/engine/`.
- FastAPI (`api/`) and MCP (`mcp_server/`) are thin adapters only.
- Every API response includes `ProvenanceMeta` (`run_id`, `source`, `fetched_at`, `is_cached`, `input_sha256`, `model_version`, `data_boundary`).

## 4. Critical 2026 Library Rules
1. **MCP Python SDK v2:**
   - `from mcp.server import MCPServer` (never `FastMCP`)
   - `mcp = MCPServer("AgroScore MRM")`
   - Use `@mcp.tool()` and `@mcp.resource()`
   - In-memory tests with `from mcp import Client` and `async with Client(mcp) as client:`
   - Never pass `port=` to `MCPServer(...)`
2. **Open-Meteo ERA5 vs Forecast seam:**
   - Bridge ~5-day Archive lag with Forecast `past_days=7` for temperature, precipitation, and ET0 only.
   - Do **NOT** splice mismatched raw Forecast soil moisture depth layers onto ERA5 soil moisture.
3. **Agmarknet (`data.gov.in`):**
   - Primary resource ID: `9ef84268-d588-465a-a308-a864a43d0070`
   - Read `DATA_GOV_API_KEY` from env.
   - Fall back cleanly to `backend/data/snapshots/agmarknet_5dist.parquet` with `is_cached=True`.

## 5. Workflow
- Read actual files before wrapping.
- Never silently swallow exceptions or invent mock values to pass tests.
- Never run `git commit`, `git push`, or edit `.gitconfig`.
- Run `ruff` + `mypy` + `pytest` (or `pnpm build`).
- End every task with a 4-line Learning Note:
  1. Files changed
  2. Key decision
  3. Edge case handled
  4. One thing for the user to inspect manually
