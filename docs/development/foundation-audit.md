# Independent foundation audit

The audit began from a clean checkout at `a4068e9822629bb617b86146e86741096153fec5`.
GitHub authenticated as `ahvnavs` and reported that the configured MindPort
origin was empty. The audit used disposable fixtures and synthetic values.

## Reproduced findings and corrections

| Baseline finding | Root cause and correction | Regression evidence |
| --- | --- | --- |
| Stale definitions remained in task output following same-size edits | The snapshot was still passed to retrieval after a stale comparison. Withhold indexed file facts for stale or unscanned state. | Same-size file edit with preserved mtime and refreshed replacement fact |
| Redirected state storage was accepted | Resolving the state base hid its symlink. Check the intact path and SQLite sidecars for redirection, wrong file types, ownership and hard links. | Base symlink, journal symlink, linked database, FIFO, private modes |
| Tracked files under a new nested repo were read | Git's outer index kept the path. Check intermediate directories for Git markers while walking the path. | Nested repository, linked worktree, submodule and symlink replacement fixtures |
| Common credential assignments escaped screening | The old matcher recognized a narrow list of provider tokens and key headers. Add conservative assignment and credential-URL patterns before metadata or excerpts can reach storage or output. | Fake values in tracked and untracked docs, config and source, plus credential paths and ignore rules |
| Invalid JSON-shaped scan data could appear unscanned | Empty objects were treated as false. Validate stored shapes and report preservation and recovery guidance. | SQLite row containing an empty JSON object |
| AST facts lost definition scope and aliases | Flattened AST walking recorded bare names and coalesced sync and async definitions. Preserve names, lines, scope, aliases and static ambiguity. | Async method, nested function, conditional aliased import, external import, cyclic local declarations, duplicate modules and package member shadowing |
| A replacement project at the same path could inherit memory | The path alone selected the project store. Bind stored identity to worktree and Git-marker filesystem identity. Migrate version 1 stores transactionally. | Schema migration, same-path replacement and relocation |
| Files exceeding remaining corpus budget could be repeatedly read | The old size check ran after file reads. Check per-file and remaining limits before reading. | Large-file and large candidate set tests, with coverage counts |
| A configuration document outranked the defining function | Flat additive scoring rewarded matching a generic word in path and heading. Boost definition coverage and reduce weak matches for well-matched queries while retaining referenced targets. | Frozen benchmark labels and baseline/audited outputs |
| Package build used legacy license metadata | The deprecated setuptools license table emitted a removal warning. Use SPDX expression and explicit license file inclusion. | Clean wheel and sdist builds and installed entry points |

The installed CLI suite verifies normal and syntax errors, both export formats,
exact byte boundaries, Unicode and escaping, fresh-process memory persistence,
duplicate note content, interrupted SQLite writers, lock contention, and rebuild
equivalence. Repository tests also cover invalid and unborn repositories, ignored
files, links, malformed files, dirty and clean views, and branch/reset workflows.
The committed workflow runs wheel and source installs on the native platform
matrix. The first run passed Linux and macOS but exposed Windows fixture
assumptions. Tests now close SQLite handles explicitly, tolerate CRLF in the
child-process readiness marker, and pin fixture checkout line endings so
a reset restores the same raw bytes. [CI runs](https://github.com/ahvnavs/MindPort/actions/workflows/ci.yml)

## Security and offline evidence

The installed benchmark and end-to-end demo ran under a Linux seccomp wrapper
that returns EPERM for `socket` and `socketpair` and applies to Git subprocesses.
A standalone socket probe under the same wrapper failed with PermissionError.
This verifies the ordinary local workflow without network access. The
[threat model](../threat-model.md) describes remaining Git metadata trust,
scanner coverage, same-user filesystem races and platform ACL assumptions.

Default exports carry paths, definitions, imports and small metadata fields.
Adversarial text remained data in indented Markdown blocks or JSON strings.
Canaries from the protected path and marker cases were absent in the stored
database and handoffs. Prompt injection remains a risk for assistants
consuming those handoffs, and sensitive data can evade the heuristic checks.

## Retrieval and measured bytes

[Benchmark source and labels](benchmark.py) define eight queries against 15
eligible files and six notes. Run it with an installed CLI or pass the
executable path. The [baseline result](benchmark-baseline.json) and
[audited result](benchmark-audited.json) capture per-query measurements.

| Measure | Baseline | Audited |
| --- | ---: | ---: |
| Relevant file instances retrieved | 13 / 13 | 13 / 13 |
| Expected first result on answerable queries | 6 / 7 | 7 / 7 |
| Unmatched query with zero file results | 1 / 1 | 1 / 1 |
| Irrelevant file inclusions | 4 | 3 |
| Expected symbols, static edges, and note kinds missing | 0 | 0 |
| Eligible benchmark corpus | 16,986 B | 16,986 B |
| Authentication Markdown handoff | 2,048 B | 2,320 B |
| Authentication JSON handoff | 2,638 B | 3,050 B |

Audited JSON contexts ranged from 1,278 to 3,050 bytes with a 4,096-byte
ceiling. Every repeated retrieval was byte-identical. The benchmark is a small
synthetic set and cannot establish general retrieval performance.

A second end-to-end workflow using `examples/demo.py` independently ran
through fresh initialization, recording memory, three edits, stale detection,
rescan and detached handoff inspection. Its updated 58,580-byte eligible corpus
produced a 2,960-byte Markdown handoff and 3,860-byte JSON context and handoff.
The detached JSON consumer recovered the task, decision, problem, documentation,
test, and implementation references with a separate state directory.

All byte counts describe serialized UTF-8 artifacts, including formatting.
They are not token measurements.
