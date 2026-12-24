# AgroScore MRM — MCP Server Setup

The AgroScore MRM MCP server (`mcp==2.4.1`, `MCPServer("AgroScore MRM")`) exposes 5 read-only governance tools and 2 resources over stdio or streamable HTTP.

## 1. MCP Inspector (Local Development)

Run from the repository root:

```bash
uv run --directory backend mcp dev src/agroscore_mrm/mcp_server/server.py
```

## 2. Claude Desktop / Cursor MCP Config

Add to `claude_desktop_config.json` or `.cursor/mcp.json` (replace `/Users/aastik/Agriproject/agroscore-mrm/backend` with your local clone path if different):

```json
{
  "mcpServers": {
    "agroscore-mrm": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/Users/aastik/Agriproject/agroscore-mrm/backend",
        "python",
        "-m",
        "agroscore_mrm.mcp_server.server"
      ]
    }
  }
}
```
