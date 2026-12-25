.DEFAULT_GOAL := help

.PHONY: help setup snapshots export-replay dev-api dev-web dev-mcp lint test ci

help: ## Show available targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Install backend and frontend dependencies
	uv sync --project backend
	pnpm --dir frontend install

snapshots: ## Refresh local ERA5, climatology, and Agmarknet snapshots
	uv run --project backend python scripts/refresh_snapshots.py

export-replay: ## Export static Replay JSON bundles for the frontend
	uv run --project backend python scripts/export_static_replay.py

dev-api: ## Run the FastAPI development server on port 8000
	uv run --directory backend uvicorn agroscore_mrm.api.main:app --reload --port 8000

dev-web: ## Run the Vite frontend development server
	pnpm --dir frontend dev

dev-mcp: ## Launch the MCP server with MCP Inspector
	uv run --directory backend mcp dev src/agroscore_mrm/mcp_server/server.py

lint: ## Run backend Ruff/mypy and frontend lint checks
	uv run --directory backend ruff check .
	uv run --directory backend mypy src
	pnpm --dir frontend lint

test: ## Run the backend test suite
	uv run --directory backend pytest -v

ci: lint test ## Run all quality gates and the frontend production build
	pnpm --dir frontend build
