"""In-memory MCP Python SDK v2 tests for AgroScore MRM."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from mcp import Client
from mcp.shared.exceptions import MCPError

from agroscore_mrm.config import settings
from agroscore_mrm.mcp_server.server import mcp


def _parse_tool_json(result: object) -> dict[str, object]:
    content = getattr(result, "content", [])
    assert len(content) > 0
    return json.loads(content[0].text)  # type: ignore[union-attr]


@pytest.mark.asyncio
async def test_mcp_list_and_call_all_tools_and_resources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "duckdb_path", tmp_path / "mcp_test.duckdb")

    async with Client(mcp) as client:
        tools_res = await client.list_tools()
        tool_names = {t.name for t in tools_res.tools}
        assert tool_names == {
            "get_climate_anomaly",
            "compute_drift_report",
            "run_stress_scenario",
            "check_shap_conformance",
            "get_model_ood_status",
        }

        res_list = await client.list_resources()
        res_uris = {str(r.uri) for r in res_list.resources}
        assert "agroscore://manifest/current" in res_uris

        # 1. get_climate_anomaly
        clim = _parse_tool_json(
            await client.call_tool("get_climate_anomaly", {"district": "Lucknow", "window_days": 90})
        )
        assert clim["district"] == "Lucknow"
        assert clim["drift_domain"] == "live_telemetry_vs_10yr_climatology"

        # 2. compute_drift_report
        drift = _parse_tool_json(
            await client.call_tool(
                "compute_drift_report",
                {"district": "Lucknow", "scenario_id": "el_nino_2023"},
            )
        )
        assert drift["cohort_drift_domain"] == "stressed_vs_baseline_cohort"
        assert drift["live_telemetry_domain"] == "live_telemetry_vs_10yr_climatology"

        # 3. run_stress_scenario (severe_drought -> inversion_warning=True)
        stress = _parse_tool_json(
            await client.call_tool(
                "run_stress_scenario",
                {
                    "rainfall_shock_pct": -55.0,
                    "price_shock_pct": -20.0,
                    "temp_shock_c": 4.0,
                    "soil_moisture_shock_pct": -40.0,
                    "lgd_pct": 52.0,
                },
            )
        )
        assert stress["inversion_warning"] is True
        assert stress["unit"] == "normalized_exposure_units"
        run_id = str(stress["run_id"])

        # 4. check_shap_conformance
        shap = _parse_tool_json(
            await client.call_tool("check_shap_conformance", {"scenario_id": "el_nino_2023"})
        )
        assert -1.0 <= float(shap["spearman_rho"]) <= 1.0  # type: ignore[arg-type]

        # 5. get_model_ood_status
        ood = _parse_tool_json(
            await client.call_tool("get_model_ood_status", {"district": "Lucknow"})
        )
        assert ood["region"] == "UP"

        # Resources: manifest + persisted run
        manifest_res = await client.read_resource("agroscore://manifest/current")
        assert "model_version" in manifest_res.contents[0].text  # type: ignore[union-attr]

        run_res = await client.read_resource(f"agroscore://runs/{run_id}")
        assert run_id in run_res.contents[0].text  # type: ignore[union-attr]

        # Error handling on invalid district & run_id
        err_res = await client.call_tool("get_climate_anomaly", {"district": "Atlantis"})
        assert err_res.is_error is True

        with pytest.raises((MCPError, ValueError)):
            await client.read_resource("agroscore://runs/nonexistent_run")
