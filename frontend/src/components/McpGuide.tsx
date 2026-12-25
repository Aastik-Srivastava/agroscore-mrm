import { CopyButton } from './CopyButton'
const tools = [
  ['get_climate_anomaly', 'Read district anomalies against seasonal normals.'],
  [
    'compute_drift_report',
    'Compare stressed and baseline feature distributions.',
  ],
  ['run_stress_scenario', 'Evaluate portfolio credit and loss metrics.'],
  ['check_shap_conformance', 'Compare feature attribution ranks.'],
  ['get_model_ood_status', 'Check support in standardized feature space.'],
]
const resources = [
  ['agroscore://manifest/current', 'Read the active model manifest.'],
  ['agroscore://runs/{run_id}', 'Read a saved risk run by ID.'],
]
const inspector =
  'uv run --directory backend mcp dev src/agroscore_mrm/mcp_server/server.py'
const config = JSON.stringify(
  {
    mcpServers: {
      'agroscore-mrm': {
        command: 'uv',
        args: [
          'run',
          '--directory',
          '<PATH_TO_REPO>/backend',
          'python',
          '-m',
          'agroscore_mrm.mcp_server.server',
        ],
      },
    },
  },
  null,
  2,
)
function Snippet({ title, text }: { title: string; text: string }) {
  return (
    <div className="snippet">
      <div className="heading">
        <code>{title}</code>
        <CopyButton text={text} />
      </div>
      <pre>{text}</pre>
    </div>
  )
}
export function McpGuide() {
  return (
    <div className="mcp-guide">
      <section className="panel">
        <h2>MCP Python SDK v2</h2>
        <p className="boundary-strip">
          <code>MCPServer</code> passes requests to <code>engine/</code>. The
          engine computes deterministic risk metrics. Clients should preserve
          returned values and provenance.
        </p>
        {(
          [
            ['@mcp.tool()', tools],
            ['@mcp.resource()', resources],
          ] as const
        ).map(([name, entries]) => (
          <div key={name}>
            <h3>
              <code>{name}</code>
            </h3>
            {entries.map(([id, note]) => (
              <div className="endpoint" key={id}>
                <code>{id}</code>
                <p>{note}</p>
              </div>
            ))}
          </div>
        ))}
      </section>
      <section className="panel">
        <h2>Client setup</h2>
        <Snippet title="MCP Inspector" text={inspector} />
        <p className="note">
          Run Inspector from the repository root. For desktop clients, replace{' '}
          <code>{'<PATH_TO_REPO>'}</code> with the absolute repository path and
          merge the server entry into your configuration.
        </p>
        <Snippet
          title="claude_desktop_config.json / .cursor/mcp.json"
          text={config}
        />
      </section>
    </div>
  )
}
