# Agent integration milestone report

## Scope and implementation

MindPort now has an optional, local MCP stdio server. The core CLI keeps its
standard-library runtime; MCP users install `mindport[mcp]`, which selects the
official MIT licensed MCP Python SDK v2 (`mcp>=2.4,<3`, Python 3.11+).
`mindport mcp --project PATH` resolves and binds one explicit project root.
No tool accepts a project-root parameter.

The server exposes eleven read-only tools: `project_status`, `repository_map`,
`search`, `dependencies`, `dependents`, `impact`, `task_list`, `task_details`,
`resume`, `context`, and `handoff_preview`. Each calls existing MindPort
business logic, validates bounded inputs, and returns structured data with
project identity, freshness, provenance, coverage limitations, and omission
information. Serialized output is bounded by default to 24,000 UTF-8 bytes
(user-selectable validated range 512–64,000). It does not claim token counts.
No source-reading, filesystem, shell, network, task mutation, import, or export
file tool is exposed. Normal local status reads do not write MindPort state.

`mindport connect` prints a reviewable command or configuration snippet and
does not edit client configuration. It supports Codex, Claude Code, Gemini
CLI, and Antigravity formats. Generic Markdown/JSON handoff remains available.
Vendor format references and the distinction between documented configuration
and native-client verification are in [the MCP guide](../mcp-integration.md).

## Verification evidence

- The full local regression suite ran on Python 3.14.4: **59 tests passed**;
  one stdio subprocess test was skipped because this constrained local runner
  did not complete the SDK child-process stdio exchange. The test remains
  enabled in native CI.
- The official SDK v2 in-memory client/server protocol test passed tool
  discovery, schemas, status and search calls, bounded output, and a new
  session reading task/checkpoint state persisted after the prior session.
- The first native CI run exercised the real SDK stdio subprocess path on
  Windows successfully. It exposed a separate Windows setup-output defect:
  the configuration snippet included a Unicode repository path in unescaped
  console text. `mindport connect` now emits ASCII escaped JSON/TOML strings
  and safely projects explanatory paths for restrictive console encodings.
  The MCP unit/protocol tests passed locally after this correction; the
  corrected cross-platform CI run is the remaining verification step.
- Direct tool tests cover all eleven tools and compare equivalent MCP and CLI
  search output. They verify stale source facts are withheld, root traversal is
  rejected, no tool schema accepts another project root, and a normal read
  does not change database modification time.
- `mindport connect` tests cover all generated formats, a project path with
  spaces and Unicode, and no client-file writes.
- A generated oversized Unicode payload fell back to an omission envelope of
  **339 serialized UTF-8 bytes** under a 512-byte limit. The nominal default
  limit is 24,000 bytes; this is an output cap, not a token measurement.
- Wheel and source distribution built locally. The wheel installed in a fresh
  Python 3.14 virtual environment without optional dependencies and ran
  `mindport --help` outside the checkout. Metadata lists MCP only under the
  `mcp` extra. Source distribution installation also succeeded with locally
  available build tooling. Offline runtime was exercised; dependency
  acquisition from package indexes was not part of offline verification.
- `pip-audit` reported no known vulnerabilities in the installed verification
  environment after updating its temporary tooling. The project runtime has no
  mandatory third-party dependencies. The optional SDK's declared transitive
  dependencies are installed only with the extra.
- A reproducible two-session synthetic-project demonstration is provided at
  [`examples/mcp_sessions_demo.py`](../../examples/mcp_sessions_demo.py). It
  uses no model/API and writes a checkpoint through the existing CLI between
  SDK client sessions. The direct protocol regression independently verifies
  this continuity path. Native stdio subprocess execution is delegated to the
  six-platform MCP CI matrix; see the final CI status below.

## Integration verification levels

| Level | Status |
| --- | --- |
| Native AI client configured and exercised | None. No Codex, Claude, Gemini, or Antigravity client session was run, and no model was used. |
| Standards-compatible vendor configuration | Snippets match current official documentation for Codex TOML, Claude `.mcp.json`, Gemini settings JSON, and Antigravity `.agents/mcp_config.json`. This verifies formats, not client operation. |
| Generic provider-independent handoff | Existing local handoff/context functionality and SDK session continuity are tested; Markdown/JSON export remains an explicit CLI action. |

## Security and limitations

MCP stdio is local and does not bind a network listener. The project root is
fixed at process startup. Tool arguments do not provide arbitrary file paths
except indexed repository references validated by the existing explorer.
Read-only describes exposed MindPort operations, not an OS sandbox; an agent
host may have independent write/command tools. Returned project and memory
text remains untrusted. No automatic context transmission occurs.

Other-language files retain file-level coverage; Python AST import edges are
static candidates and do not represent runtime calls or complete impact.
Stale source relationships are withheld under the same freshness contract as
the CLI. Imported and user-authored records retain their provenance.

The local sandbox did not independently establish stdio child-process
interoperability, nor did this milestone run a native AI client on any OS.
These are not represented as proven. Windows and macOS stdio results must be
read from the final native CI run. This report must be updated with that run's
conclusion before the milestone is considered complete.

## Final native CI

The initial run of commit `86126963c64d1fe97b35c360a32f0a37f6c2337d`
confirmed the Windows stdio subprocess exchange, but failed Windows config
generator checks on the Unicode console path described above. A correction is
committed separately and its native CI must complete before acceptance. The
workflow has six OS/Python
combinations for the optional MCP extra (Linux, Windows, and macOS Intel on
Python 3.11 and 3.14), running the subprocess protocol test and configuration
generator check. No formal release is part of this milestone.
