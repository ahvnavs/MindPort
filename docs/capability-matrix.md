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

The official Python MCP SDK v2 client and server were exercised against all
MindPort tools in protocol-level sessions, including negotiation, discovery,
unknown-tool errors, project-root binding, empty-task handling, and separate
persistent sessions. The configured stdio subprocess path passed native CI
on Linux x64, Windows x64, and macOS ARM64. No native AI-assistant client was
used. The optional MCP extra is not supported on macOS Intel because the
SDK's mandatory cryptography dependency has no current Intel wheel.
No native client model was used. Configuration compatibility is based on
official vendor documentation and is not represented as native-client proof.
