# MindPort capability matrix

| Capability | Core CLI | Optional MCP | Evidence boundary |
| --- | --- | --- | --- |
| Project identity and freshness | `status --json` | `project_status` | Existing local snapshot contract |
| Repository structure and Python symbols | `map --format json` | `repository_map` | File-level coverage for other languages |
| Code and engineering memory retrieval | `search --format json` | `search` / `context` | Deterministic lexical matching, not semantic AI search |
| Static import exploration | `dependencies`, `dependents`, `trace` | `dependencies`, `dependents` | Static import candidates, not runtime call graph |
| Potential change impact | `impact` | `impact` | Evidence paths and heuristics, incomplete by definition |
| Tasks and progress | task, history, checkpoint, resume | task list/details and resume | Local authored/imported provenance retained |
| Portable agent context | `handoff` | in-memory `handoff_preview` | Export file creation stays in CLI |
| Write engineering records | Local CLI | Not exposed | Task/decision/checkpoint/evidence writes stay local |
| Coding-assistant setup | Manual | `connect` snippet generator | Prints only; does not change client settings |
| AI inference or data sync | None | None | No provider, cloud, telemetry, or external memory dependency |

## Client configuration and verification status

| Client | Vendor-documented local MCP form | Generator output | Client itself exercised |
| --- | --- | --- | --- |
| Codex CLI | TOML `[mcp_servers.*]`, stdio command and args | `mindport connect codex` | No |
| Claude Code | project `.mcp.json`, `mcpServers` stdio entry | `mindport connect claude` | No |
| Gemini CLI | `.gemini/settings.json`, `mcpServers` | `mindport connect gemini` | No |
| Antigravity | `.agents/mcp_config.json`, `mcpServers`, stdio command and args | `mindport connect antigravity` | No |
| Generic consumer | Markdown/JSON handoff | `mindport connect` and `mindport handoff` | Handoff CLI exercised |

The official Python MCP SDK v2 client and server were exercised against the
MindPort tools in protocol-level in-memory sessions, including connection
negotiation, tool discovery, calls, errors, output budgets, and separate
persistent sessions. The configured stdio process path has not been
independently exercised end-to-end in this environment.
No native client model was used. Configuration compatibility is based on
official vendor documentation and is not represented as native-client proof.
