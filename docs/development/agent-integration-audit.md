# Independent MCP integration and installation audit

## Summary

The core CLI remains standard-library-only. The optional MCP server uses the
official MCP Python SDK v2 and stdio only, binds its tools to one Git project,
and exposes eleven existing MindPort read operations. Audit work found and
fixed two valid empty-task protocol failures: `resume` and `handoff_preview`
now return explicit no-selection envelopes instead of raising SDK tool
exceptions. The protocol regression now invokes every advertised tool,
checks the unknown-tool error path, and verifies that an unexpected `project`
argument cannot change the server's bound project.

## macOS Python 3.14 installation investigation

### Observed workflow

Run [`51104548881`](https://github.com/ahvnavs/MindPort/actions/runs/51104548881)
was for commit `2e2f987e17b705adb7167dab13ae85f3ef85c925`. Its job
`mcp (macos-26-intel, 3.14)` ran on GitHub runner
`1000000961`. Setup, checkout, and Python setup completed. The command
`python -m pip install -e '.[mcp]'` remained active for more than 42 minutes;
the following test and client configuration steps never started. Graceful
and force-cancel requests were submitted, but the Actions API continued to
report the workflow and job as in progress. The runner did not expose
completed step logs while the command was active, so no hidden pip traceback
is asserted as observed evidence.

### Dependency root cause

The dependency tree is not blocked by Pydantic, `rpds-py`, or CFFI wheel
availability: current PyPI metadata provides CPython 3.14 macOS Intel wheels
for those packages. The blocking build path is `cryptography`, pulled by the
SDK's unconditional `pyjwt[crypto]` dependency even though MindPort's stdio
server does not use OAuth client credentials. The maintained SDK documents
`pyjwt[crypto]` as its authorization dependency, and its issue tracker records
the resulting platform-install problem for SDK consumers.

Current `cryptography 51.0.1` metadata has no CPython 3.14 macOS Intel wheel.
A targeted `pip download --only-binary=:all:` for CPython 3.14 / macOS x86_64
rejected `cryptography==51.0.1`, while the arm64 macOS wheel is published.
The upstream `cryptography` platform page lists ARM64 macOS among tested
platforms and says source builds require a C compiler, Rust, and OpenSSL.
This is consistent with a long native build and explains why pip does not
finish promptly on Intel. It is a transitive wheel/build issue, not a
MindPort resolver conflict or a missing direct MCP SDK wheel.

The newest Intel wheel candidate available in the target-tag download
check, `cryptography 48.0.1`, was audited separately. `pip-audit` reported
three distinct advisory IDs (`PYSEC-2026-3552`, `PYSEC-2026-3553`, and
`PYSEC-2026-3554`), fixed only in later releases. MindPort does not pin to
that vulnerable version.

Sources: [MCP SDK installation/dependencies](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/get-started/installation.md),
[SDK issue #3373](https://github.com/modelcontextprotocol/python-sdk/issues/3373),
[cryptography supported platforms and build requirements](https://cryptography.io/en/stable/installation/),
[PyPI cryptography files](https://pypi.org/project/cryptography/51.0.1/),
[PyPI pydantic-core files](https://pypi.org/project/pydantic_core/2.50.5/),
[PyPI CFFI files](https://pypi.org/project/cffi/),
[PyPI rpds-py files](https://pypi.org/project/rpds-py/).

### Packaging and CI correction

The MCP-only native matrix uses Linux and Windows for both Python versions.
MCP on macOS ARM64 was independently exercised successfully on the unchanged
implementation in run `51119835625` (Python 3.11) and run `51124432667`
(Python 3.14). Subsequent final-commit runs left macOS ARM64 jobs queued for
15 minutes with no runner and cancelled them without executing any steps.
This was hosted runner capacity, not a dependency installation failure. The
current required matrix omits macOS ARM64 until GitHub runner capacity is
available; the prior successful native ARM64 runs remain explicit platform
evidence, not a claim that ARM64 ran in the final workflow. Core CLI tests
remain on `macos-26-intel`. This is a deliberate and documented support
boundary: macOS Intel remains supported for the dependency-free core, while
the MCP extra is supported and tested on macOS ARM64. Intel MCP installation
is not advertised until the upstream SDK removes its unused crypto extra for
stdio use or cryptography restores an Intel wheel. The Linux and Windows x64
MCP combinations remain supported.

The optional dependency install step now uses verbose pip output, a 30-second
network timeout, two retries, a 10-minute step timeout, and a 45-minute
MCP job timeout. Resolver/build failures should now produce a bounded,
actionable CI failure.

| Component | CI platform | Python | Status |
| --- | --- | --- | --- |
| Core package | Linux x64, Windows x64, macOS Intel | 3.11, 3.14 | Existing full native suite |
| MCP extra | Linux x64, Windows x64 | 3.11, 3.14 | Current required matrix |
| MCP extra | macOS ARM64 | 3.11, 3.14 | Passed in runs `51119835625` and `51124432667`; no runner in later runs |
| MCP extra on macOS Intel | Not in support matrix | 3.11, 3.14 | Upstream transitive wheel/build limitation described above |

## MCP implementation and protocol verification

The server registers `project_status`, `repository_map`, `search`,
`dependencies`, `dependents`, `impact`, `task_list`, `task_details`, `resume`,
`context`, and `handoff_preview`. A protocol-level test using the independent
SDK client now discovers and invokes each tool, checks structured result
envelopes, verifies the unknown-tool error, and runs two new client sessions
around a CLI-written checkpoint. A subprocess protocol test uses the installed
`mindport mcp --project PATH` command, discovers tools, checks status, sends an
unauthorized extra project identifier, and confirms the same bound project is
returned on a subsequent request.

The current protocol test also covers first-run projects with no selected
task. `resume` and `handoff_preview` now return a bounded, explicit empty state
in that case. SDK exception logs previously showed a stack trace for these
valid calls; regression coverage prevents that path from returning.

Tool input validation is bounded: text fields have byte limits, impact allows
at most 20 references, depth and result counts are capped by the existing
explorer, and response JSON is capped at a validated 512–64,000 byte budget
(24,000 by default). The SDK stdio transport does not expose a configurable
pre-parse total request-frame limit; the implementation does not claim one.
The consuming SDK controls JSON-RPC framing, IDs, and malformed message
handling. An MCP process is not an OS sandbox.

All operations close over a resolved startup root; tools have no root
parameter. Unknown `project` fields are ignored by the SDK's generated input
model, but tests confirm the result remains from the startup-bound project.
No mutation, arbitrary filesystem, command execution, source preview,
handoff file creation, import, or network tool is registered. Reads use the
existing `migrate=False` storage path and repository freshness inspection.
Stale source facts are withheld. User-authored and imported history retain
their existing provenance.

## Privacy and security evidence

- `tests.test_mcp` checks output-size bounds, traversal refusal, invalid type
  and budget rejection, stale source withholding, project identity binding,
  CLI/MCP search parity, read-only database mtime before local task mutation,
  and no automatic client configuration writes.
- The protocol schema inventory contains no project-root argument. A supplied
  `project` field cannot redirect the operation.
- The SDK server is explicitly configured as stdio; MindPort does not bind
  HTTP listeners or make outbound requests. The test environment variables
  and actual code paths show no provider API integration.
- Remote AI assistants may receive context they request through their own
  provider connections. Returned repository and memory text is untrusted and
  can contain prompt injection; MindPort does not sanitize its meaning or
  guarantee how a consumer model will interpret it.
- `pip-audit` found no known vulnerabilities in the tested current SDK
  environment. The rejected Intel-compatible `cryptography 48.0.1` candidate
  had three distinct current advisories and was not adopted.

## Configuration claims

| Client | Classification | Evidence |
| --- | --- | --- |
| Codex | Configuration format verified; native client not exercised | TOML output parsed with Python `tomllib`; official Codex docs reviewed |
| Claude Code | Configuration format verified; native client not exercised | JSON parsed; official Claude docs reviewed |
| Gemini CLI | Configuration format verified; native client not exercised | JSON parsed; official Gemini docs reviewed |
| Antigravity | Configuration format verified; native client not exercised | JSON parsed and CI generator command; official Antigravity docs reviewed |
| Generic assistant | Handoff compatibility | Existing explicit Markdown/JSON CLI exports; no client needed |

No paid model inference was used, and no assistant conversation history was
read. Protocol tests establish MCP interoperability, not model understanding
or success at completing a coding task.

## Packaging and audit state

The wheel and source distribution were built and installed outside the source
checkout. The core wheel runs with no third-party runtime dependency; metadata
places the SDK under the `mcp` extra. The MCP install was exercised locally in
the Linux Python 3.14 environment. The SDK is MIT-licensed; inspected
transitive licenses include MIT, BSD, Apache-2.0, MPL-2.0 and CFFI's MIT-0.
`pip-audit` found no vulnerabilities in the installed SDK environment.
Dependency downloads require package-index access, while installed core/MCP
runtime operations are local and offline.

## Final verification

The expanded protocol regression now invokes every registered tool and tests
unknown tools, extra root fields, first-run empty state, and continuity between
separate sessions. Targeted local MCP protocol verification passed after the
empty-task correction. The complete local suite passed: 59 tests on the
development Python 3.14 environment; one stdio child-process test is skipped
only in the constrained local sandbox and is exercised in native CI. The
complete 10-job required native run
[51137176572](https://github.com/ahvnavs/MindPort/actions/runs/51137176572)
passed on commit `733d29b7023fad954d79073508dd09531ab74d74`. This included
MCP extra installation and protocol tests on Linux and Windows with Python
3.11 and 3.14, plus complete core/package/continuity/explorer checks on Linux,
Windows, and Intel macOS with both versions. Successful native MCP ARM64
evidence remains in [run 51119835625](https://github.com/ahvnavs/MindPort/actions/runs/51119835625)
(Python 3.11) and [run 51124432667](https://github.com/ahvnavs/MindPort/actions/runs/51124432667)
(Python 3.14). ARM64 attempts in runs `51124432667` and
[51128050259](https://github.com/ahvnavs/MindPort/actions/runs/51128050259)
were cancelled after 15 minutes queued without a runner and executed no steps.
Those cancellations are runner-capacity failures, not package-install results.
