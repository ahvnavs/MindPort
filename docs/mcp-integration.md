# Coding assistant integrations

MindPort keeps project memory in local storage outside the repository. An AI
assistant's conversation is temporary session context; its native memory is
owned and managed by that assistant; MindPort is a separate, provider-neutral
engineering record that can be read by different clients.

## Install and run locally

The core package has no third-party runtime dependencies. Add the optional
official MCP Python SDK when you want an agent connection:

```sh
python -m pip install 'mindport[mcp]'
mindport init
mindport scan
mindport task start 'Refresh token handling' --goal 'Keep refresh behavior compatible'
mindport mcp --project "$PWD"
```

The server uses local stdio only. It binds to the Git root resolved from the
explicit `--project` path. Client tools do not accept a project or filesystem
root parameter. The process is not an operating-system sandbox. A consuming
agent may have separate file-editing or command tools.

## Reviewed configuration snippets

Generate snippets for the current Git project without changing a client file:

```sh
mindport connect codex
mindport connect claude
mindport connect gemini
mindport connect antigravity
```

Merge the result with the existing file and retain other entries. The path is
passed as an argument, so spaces and Unicode do not require shell quoting in
the JSON examples.

Codex uses `~/.codex/config.toml` (or trusted project `.codex/config.toml`):

```toml
[mcp_servers.mindport]
command = "mindport"
args = ["mcp", "--project", "/absolute/project path"]
```

Claude Code supports project `.mcp.json` and `mcpServers` entries. Gemini CLI
uses `mcpServers` in `.gemini/settings.json`. Antigravity documents local
stdio entries under `mcpServers` in `.agents/mcp_config.json`; use its `/mcp`
command or MCP settings view to confirm the actual connection. Generated
configuration is standards-compatible setup guidance; it does not claim a
client-specific model session has interpreted MindPort records correctly.

Verification differs by client. In Codex, inspect `/mcp`; Claude Code uses
`/mcp`; Gemini CLI uses `/mcp list`; Antigravity CLI uses `/mcp`. Restart or
reload the client after merging configuration if needed.

## Exposed tools

All results are structured JSON objects. Every tool includes project identity,
freshness, limitations, and explicit omission metadata. Tool payloads are
limited to 24,000 serialized UTF-8 bytes by default and allow a validated
512–64,000 byte `budget_bytes` override. No token count is claimed.

| Tool | Inputs | Operation |
| --- | --- | --- |
| `project_status` | `budget_bytes` | Project identity, freshness, eligible file counts, exclusions, refresh guidance |
| `repository_map` | `depth`, `limit`, `budget_bytes` | Bounded indexed structure, symbols, static relationships |
| `search` | `query`, optional `type`, `limit`, `budget_bytes` | Deterministic search over indexed code and memory |
| `dependencies` | `reference`, `depth`, `limit`, `budget_bytes` | Outgoing static import candidates |
| `dependents` | `reference`, `depth`, `limit`, `budget_bytes` | Incoming static import candidates |
| `impact` | `references`, `depth`, `limit`, `budget_bytes` | Potential impact with relationship paths |
| `task_list` | `limit`, `budget_bytes` | Task list and selected task |
| `task_details` | `task_id`, `budget_bytes` | Task objective, acceptance criteria, state, provenance, recent history |
| `resume` | optional `task_id`, `budget_bytes` | Existing bounded continuity resume |
| `context` | `query`, `budget_bytes` | Existing deterministic retrieval without raw source excerpts |
| `handoff_preview` | optional `task_id`, `budget_bytes` | Portable handoff preview in memory; no file write |

Python AST relationships are static candidates, not runtime call graphs. Other
languages receive file-level coverage. Stale source facts are withheld by the
same freshness inspection used by the CLI. Imported history and user-authored
decisions remain distinct from observed repository facts. A rescan must be
requested through the local CLI (`mindport scan`).

## Security model

MCP exposes read-only operations only. It has no arbitrary command, source
read, mutation, import, credential, network, or export-file tool. The local CLI
remains the interface for task updates, decisions, evidence, checkpoints,
portable handoff export, and scanning. The stdio process may update ordinary
operating-system read metadata; it issues no MindPort database writes.

The process still invokes MindPort's bounded local Git metadata/snapshot
inspection, with Git hooks and external config disabled by the existing
repository layer. It does not execute source code or hooks. MCP is not a
sandbox for the agent host, and returned repository or memory text is
untrusted data that the consuming assistant must treat as data.

Never place credentials in task notes or source excerpts. MindPort's sensitive
file exclusions are useful but are not a complete secret detector. Context
may leave the machine if the user connects a cloud AI client and asks that
client to use it; MindPort itself makes no network connection or automatic
transmission.

## Client capability levels

| Client | Configuration documented by vendor | MindPort config generator | Native client connection independently exercised |
| --- | --- | --- | --- |
| OpenAI Codex CLI | TOML MCP server table | Yes | No; generic MCP protocol tested |
| Claude Code | `.mcp.json` / `mcpServers` | Yes | No; generic MCP protocol tested |
| Gemini CLI | `settings.json` / `mcpServers` | Yes | No; generic MCP protocol tested |
| Google Antigravity | local stdio in `.agents/mcp_config.json` | Yes | No; generic MCP protocol tested |
| Generic Markdown/JSON consumer | Existing `handoff` export | `mindport connect` gives fallback | Handoff is client-independent |

Vendor formats were checked against official docs: [Codex MCP](https://developers.openai.com/codex/mcp/),
[Claude Code MCP](https://docs.anthropic.com/en/docs/claude-code/mcp),
[Gemini CLI MCP](https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/mcp-server.md),
and [Antigravity MCP](https://antigravity.google/docs/mcp/). `mindport connect`
prints reviewable instructions and never edits personal configuration.

The optional implementation uses the official MIT-licensed
[MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), currently
constrained to `>=2.4,<3`, the SDK's maintained stable v2 line. Its server
supports the 2026-07-28 protocol and legacy 2025-11-25 clients. It adds the
SDK's declared transitive dependencies only when the extra is selected. The
standard-library core remains installable without them.

### Platform support for the optional extra

The MCP extra is verified on Linux x64, Windows x64, and macOS ARM64 with
Python 3.11 and 3.14. The core CLI remains verified on macOS Intel with both
Python versions. The MCP extra is not currently supported on macOS Intel.
SDK 2.4 declares `pyjwt[crypto]` unconditionally, although its crypto use is
in the OAuth client-credentials path; MindPort uses only stdio. The current
`cryptography` release does not publish an Intel macOS wheel, so pip falls
back to a Rust/C/OpenSSL source build. The upstream [cryptography platform
matrix and macOS build prerequisites](https://cryptography.io/en/stable/installation/)
list ARM64 macOS as tested and require Rust, a C compiler, and OpenSSL for
source builds. The SDK tracks this unconditional dependency as an
[upstream installation issue](https://github.com/modelcontextprotocol/python-sdk/issues/3373).

We audited the last available Intel macOS wheel release,
`cryptography 48.0.1`, and found three distinct current vulnerability
advisories. MindPort does not pin to that vulnerable release. Intel MCP
installation is therefore outside the supported matrix until upstream
publishes a compatible wheel or removes the unused crypto extra from stdio
server installations. A manual source build is not advertised as supported.

MCP tool inputs have per-field UTF-8 length and collection limits, traversal
bounds, and serialized response-byte budgets. The SDK stdio transport does not
expose a configurable pre-parse request-frame byte limit, so MindPort does not
claim a hard total incoming-message size cap. The process runs with the user's
normal OS permissions and is not a sandbox.

The previously stalled macOS 26 Intel GitHub job was observed in the optional
dependency installation step for more than 42 minutes. GitHub's runner did
not acknowledge graceful or force cancellation, and its in-progress logs
were unavailable. This establishes a hosted-runner stall during installation,
not the exact command output. Independent package metadata explains the
underlying installation path: no current Intel macOS `cryptography` wheel is
available, while current ARM64 macOS wheels are available. The optional MCP
The MCP extra has passed on macOS ARM64 with Python 3.11 and 3.14 in runs
`51119835625` and `51124432667`. Later final-commit attempts for both ARM64
matrix slots were cancelled after 15 minutes queued without a runner. The
current required MCP matrix therefore covers Linux and Windows on both Python
versions; the successful ARM64 runs are retained as platform evidence, and the
current full core matrix continues to exercise macOS 26 Intel. This runner
capacity limitation is recorded rather than treated as an installation pass.

## Troubleshooting

- `No module named mcp`: install `mindport[mcp]` in the same environment used
  by the client command.
- Client cannot find the executable: use an absolute `command` path in the
  snippet or make the environment's scripts directory visible to the client.
- Wrong project: regenerate the snippet while inside the intended Git
  checkout and verify the `--project` argument.
- Stale or unscanned facts: run `mindport status`, then `mindport scan`.
- Empty search: use an exact symbol or file path, or inspect `project_status`
  for freshness and coverage.
- Server output looks malformed: ensure the configured command is MindPort
  itself and that no shell wrapper prints to stdout. MCP stdout is reserved for
  protocol messages.
- Need to switch clients without MCP: run `mindport handoff --format json`
  and explicitly review/export the compact handoff.
