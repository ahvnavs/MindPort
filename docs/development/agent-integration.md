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
  discovery, schemas and every registered tool call, including first-run
  empty-task handling, unknown-tool errors, root-field attempts, bounded
  output, and a second session reading task/checkpoint state persisted after
  the first session.
- The first native CI run exercised the real SDK stdio subprocess path on
  Windows successfully. It exposed a separate Windows setup-output defect:
  the configuration snippet included a Unicode repository path in unescaped
  console text. `mindport connect` now emits ASCII escaped JSON/TOML strings
  and safely projects explanatory paths for restrictive console encodings.
  Native Windows stdio subprocess tests then passed for both Python versions.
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
- The stalled macOS Python 3.14 install is traced to the MCP SDK's unconditional
  `pyjwt[crypto]` dependency. Current `cryptography` has no Intel macOS wheel,
  so Intel attempts a Rust/C/OpenSSL source build; the last Intel wheel
  candidate audited has three distinct security advisories. The support matrix
  therefore verifies MCP on macOS ARM64 while core CLI remains on Intel.
  Installation logs and platform evidence are recorded in the
  [independent audit](agent-integration-audit.md).
- A reproducible two-session synthetic-project demonstration is provided at
  [`examples/mcp_sessions_demo.py`](../../examples/mcp_sessions_demo.py). It
  uses no model/API and writes a checkpoint through the existing CLI between
  SDK client sessions. The direct protocol regression independently verifies
  this continuity path. Native stdio subprocess execution is covered by the
  six-platform MCP CI matrix.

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

The constrained local sandbox did not complete the SDK child-process exchange;
native CI is the evidence for stdio subprocess interoperability. No native AI
client session or model inference was run. MCP on macOS Intel is outside the
documented support matrix due the SDK's unconditional cryptography dependency.

## Final native CI

The last pre-recovery run, `51104548881`, passed all 11 other jobs but left
macOS Intel Python 3.14 stalled in optional dependency installation. The
recovery changes move MCP-only macOS coverage to ARM64, add bounded verbose pip
diagnostics, and preserve full core macOS Intel tests. In workflow run
`51119835625`, the macOS 26 ARM64 Python 3.14 job remained queued for 15
minutes with no runner and no steps, then was cancelled. MCP-only macOS jobs
now retain the successful macOS ARM64 MCP evidence from runs `51119835625`
(Python 3.11) and `51124432667` (Python 3.14). On `51124432667`, its Python
3.11 job was cancelled while queued without a runner. In the next run,
`51128050259`, the macOS 15 Python 3.14 job was likewise cancelled after 15
minutes queued with no steps. The current required matrix omits macOS ARM64
until GitHub hosted runner capacity is available; the core matrix still tests
Intel macOS. The complete ten-job matrix passed on commit
`733d29b7023fad954d79073508dd09531ab74d74` in
[run 51137176572](https://github.com/ahvnavs/MindPort/actions/runs/51137176572).
All Linux/Windows MCP jobs and all Linux/Windows/Intel macOS core jobs passed
for Python 3.11 and 3.14. Native ARM64 MCP checks passed in runs
`51119835625` and `51124432667`; later ARM64 attempts had no assigned runner
and were cancelled without executing steps. The documentation-only audit
commit is followed by its own workflow run, reported in the final completion
summary. No formal release is part of this milestone.
