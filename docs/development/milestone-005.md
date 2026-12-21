# Milestone 005 · Repository intelligence and terminal explorer

The implementation extends accepted commit `7167dada7ebe5a5ed0d30bdcd670bdd292f0f0a3`.
It adds `map`, `search`, `dependencies`, `dependents`, `trace`, `impact`,
and `ui`. The existing index, task store, freshness comparison, retrieval,
and versioned handoff format remain the underlying contracts.

## Evidence and workflow

The disposable authentication fixture contains a Python service, a file-level
TypeScript client, tests, two tasks, a recorded design decision, and task
checkpoints. The installed CLI initializes and scans it, locates
`refresh_token`, checks import directions, traces the database/cache cycle,
examines the active task's history and builds a resume and portable handoff.
The route imports authentication directly. The server and route test are
therefore transitively associated. `tests/test_auth.py` is included using a
filename heuristic. The Authenticator decision is linked by an explicit
recorded reference. These expectations are asserted against the CLI JSON.

The graph contains directory containment, Python module candidates,
scoped AST definitions, static internal imports, unresolved candidates and
task, decision or note associations. Traversal records direction, source
locations, provenance, paths, revisits and bounds. Search verifies literal
identifiers, snake_case, camelCase, initials, Unicode normalization, filters,
ambiguous references and empty results.

The terminal presents Home, Repository, Relationships, Search, Tasks,
Timeline, Context and Help. The pseudoterminal harness exercises forward and
reverse Tab, search/result navigation, task and history views, context export,
light and monochrome modes, resizing, normal exit and SIGINT. It checks
the terminal attributes, cursor and alternate-screen restoration. The
non-interactive dashboard and existing task and resume commands cover
essential operations for redirected output.

[Demo and tutorial](../exploration-tutorial.md) · [CLI reference](../cli.md) ·
[Keyboard shortcuts](../keyboard-shortcuts.md)

## Measurements

The benchmark uses a synthetic 1,012-file repository with 14,041 graph
nodes and 1,008 resolved imports. It records 11 samples per operation
on Linux x86_64 under WSL2 with four visible CPUs, Python 3.14.4 and Git
2.53.0. The JSON records median and maximum milliseconds for map, search,
graph construction with inspection, traversal, impact, CLI context and
dashboard startup. Median timings were 229.71 ms for graph construction
and freshness inspection, 4.76 ms for map, 72.49 ms for search, 0.02 ms for
trace, 2.57 ms for impact, 463.51 ms for CLI resume, and 373.08 ms for
a redirected dashboard. The first interactive Home frame on the smaller
demonstration repository took 133.88 ms. In-memory map, search,
trace and impact measurements use an already constructed graph.

[Measured samples and environment](explorer-measurements.json) ·
[Measurement and terminal harness](explorer_evidence.py)

## Privacy and dependency audit

MindPort has no third-party Python runtime or optional UI dependencies.
The implementation uses Python's standard library and the existing system
Git prerequisite. The project and wheel declare MIT. The existing setuptools
requirement remains build-time only. Playwright/Chromium was used separately
to rasterize the terminal frames. The Playwright package declares Apache-2.0,
its greenlet dependency declares MIT and PSF-2.0, and Chromium ships its
license notices. These capture tools are outside the MindPort package.
The installed CLI passed the synthetic workflow and the actual terminal
exercise under an inherited Linux seccomp filter denying socket creation
and connection calls.

Screens render untrusted repository and memory data as escaped text. The graph
withholds stale code facts and labels imported associations as historical.
Navigation never opens source files for preview and never executes recorded
commands. Export requires an explicit path and uses the CLI's exclusive-create
writer. See the [threat model](../threat-model.md).

## Verification and publication

The local suite contains 45 tests, including the 35 accepted regressions and
10 explorer tests. The package was built as a wheel and source distribution.
The native workflow verifies source and wheel installs, the entire regression
suite, and both demos on Linux, macOS 26 Intel and Windows with Python 3.11 and 3.14.
Linux and macOS also run the pseudoterminal exercise. The native workflow
records the tested commit and per-job results. The first run passed both
Linux and both Windows jobs. The macOS 3.14 job passed its tests and demos,
then timed out at pseudoterminal shutdown. The harness now drains terminal
output while the process exits and cleans up a child if an assertion fails.
The terminal restores its saved flags immediately on exit. The verification
accounts for platform normalization of default speeds and canonical-mode
control character slots. The Intel macOS run identified Darwin's transient
`PENDIN` flag after returning to canonical input. The verification compares
the remaining terminal flags, speeds, control characters and escape cleanup.
[Darwin termios definitions](https://raw.githubusercontent.com/apple-oss-distributions/xnu/main/bsd/sys/termios.h)
The macOS 3.11 job reported no executed steps in the first run.
The macOS jobs were moved to GitHub's standard macOS 26 Intel runner
after extended queues on the Arm runner label. No formal version was published.

[GitHub-hosted runner reference](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) ·
[Initial CI run](https://github.com/ahvnavs/MindPort/actions/runs/50864989478) ·
[Native CI results by commit](https://github.com/ahvnavs/MindPort/actions/workflows/ci.yml) ·
[Repository commit history](https://github.com/ahvnavs/MindPort/commits/main/)

## Terminal captures

Chromium rasterized the actual ANSI output of the installed CLI captured from
a pseudoterminal. The images show the live synthetic fixture.

- [Home](screenshots/home.png)
- [Search](screenshots/search.png)
- [Relationships](screenshots/relationships.png)
- [Timeline](screenshots/timeline.png)
- [Context](screenshots/context.png)

## Remaining limitations

Python semantics cover static imports and AST definitions. Runtime imports,
call edges and other language semantics remain outside coverage. Impact
results depend on eligible indexed files and bounded traversal. The terminal
can briefly display results from the last freshness check between checks.
The native Windows CI exercises snapshots and the platform-independent UI
state machine. The real terminal harness requires POSIX. No universal
screen-reader claim is made. Character cell widths can differ by terminal.

[Static-analysis and impact limitations](../analysis-limitations.md)
