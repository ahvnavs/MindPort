# Independent repository intelligence audit

The audit began from `3a1bd1121228b499064790b5ddff1d34984dd1dc`. The baseline
wheel and the corrected CLI were exercised in separate processes against
disposable Git repositories and private state directories. Expected
relationships and relevance judgments come from the audit fixture.

## Reproduce the checks

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
python examples/continuity_demo.py
python examples/exploration_demo.py
python docs/development/repository_intelligence_audit.py --benchmark --results audit.json
```

The last command requires a POSIX pseudoterminal. Windows verification uses
`python docs/development/windows_console_audit.py` in a runner that can allocate
a Win32 console. It inputs keystrokes through the native console input buffer
and reads the console screen buffer. JSON and redirected snapshot tests also
run on Windows. For fresh PNG captures, the POSIX script accepts
`--screenshots DIRECTORY` with separately installed Playwright and Chromium.

[Independent source fixture and assertions](../../tests/test_intelligence_audit.py) ·
[Installed CLI PTY and performance harness](repository_intelligence_audit.py) ·
[Native Windows console harness](windows_console_audit.py) ·
[Windows input API](https://learn.microsoft.com/en-us/windows/console/writeconsoleinput) ·
[Windows screen-buffer API](https://learn.microsoft.com/en-us/windows/console/readconsoleoutputcharacter)

## Findings and corrections

| Reproduced baseline observation | Root cause and correction | Regression evidence |
|---|---|---|
| A trace through the entry module returned six rows for three distinct destinations. | Revisited edges populated result rows. Breadth-first traversal now returns each reached file once, retaining the revisit count and cycle detection. | Diamond, repeated imports, self-reference, cycle, depth and 240-file fan-out checks. |
| A blocker reached through a decision had a disconnected explanation. | Impact skipped the task-to-decision link. The explanation now follows the decision, task and historical checkpoint edges. | The fixture asserts every consecutive endpoint on the decision-only blocker path and excludes the unrelated task. |
| Map JSON exposed edge references to root and module nodes absent from the response. | Node and edge display limits were applied without closing the edge endpoint set. A bounded endpoint collection now makes returned edges self-contained. | Every returned endpoint resolves inside the map projection. |
| An explicit dotted import underneath a file module could be resolved as a package child. Imports on one line shared a source location. | Candidate resolution now checks indexed package ancestors and records each import alias's byte column. Previous analysis snapshots require a scan. | An ordinary ancestor, ambiguous module, relative import beyond its package, and separate same-line imports. |
| An exact path query included four unrelated files, and identifier variants picked up a shared generic token. | Unrestricted one-token overlap admitted weak code matches. Code token matches now require full coverage when literal matching fails. | The independent relevance judgments measure recall, first position and irrelevant inclusions. |
| An invalid argument could reach argparse's terminal error with control bytes. Wide text could lose characters between wrapping and clipping. | CLI diagnostics now escape untrusted text, and terminal details wrap by cell width. JSON retains the original record text. | Control-byte assertions across snapshots, error messages, previews, search, impact and terminal views. |
| Rechecking an edited tree could reload the graph from a separate transaction while building context from the first snapshot. | Refresh adopts the graph from the checked observation and transaction. The history projection loads records in one query. | Live same-size edit and stale-to-fresh transition, imported history regression and read-only context checks. |
| EOF during a prompt was treated as interrupt-like input and could leave the application taking input. | End-of-input exits even during a prompt. Terminal cleanup restores output controls and input settings and discards queued keys. | Real PTY EOF, SIGINT, normal exit and corrupted-storage error after startup. |
| The destination existed while an export was still being written and interrupted cleanup operated on the final path. | Export stages and syncs in the destination filesystem, then publishes exclusively. POSIX uses pinned directory descriptors and detects replacement before publication. Interactive export reviews the destination before confirmation. | Simulated interruption and permission failure, replaced directory, existing file, linked destinations, outside-project export and explicit cancellation. |

The scan format carries an analysis version. This invalidates previous index
semantics without a SQLite schema change or a change to checkpoint and handoff
signatures. The fixture killed a scan process after observation and before
publication. The previous committed scan survived and was reported stale
until a new scan completed.

## Graph, impact and retrieval

The fixture contains 20 indexed files across multiple packages, including a
nested package and a TypeScript file. The assertions independently count
directories, validate exact source and target sets, check that symbol nesting
and import provenance match the fixture, and ensure an ambiguous or missing
candidate has no fabricated target. The long workload and the 240-file
fan-out exercise bounds separately. Conflicting decisions remain claims with
file references. A decision for the TypeScript client stays outside engine
impact. The linked route test has an import path. The filename-only
`test_core.py` match has heuristic provenance.

On ten judged queries, both versions retrieved **10 of 10 relevant items**
in the top five. The first result was relevant on **9 of 9 queries with
relevant items**. Irrelevant top-five inclusions fell from **8 to 2**, with
both remaining inclusions in the prose query about refresh token rotation.
The unrelated query returned zero rows. These measurements describe this
fixture's judgments. [Exact returned rankings](repository-intelligence-audit-measurements.json)

## Terminal and export

The independent session navigates Home, Repository, Relationships, Search,
Tasks, Timeline, Context and Help over the fixture. It checks Tab and reverse
Tab, search result selection, back navigation, a session-local task change,
byte budgets, export review, cancellation, an existing file, a missing
directory, refresh, theme changes and a 22-column resize. It checks live
invalidation of a same-length edit with preserved timestamps, then rebuilds
the index and searches the new symbol. The harness verifies supported exit
paths with effective terminal mode, cursor, alternate-screen, color and
bracketed-paste cleanup assertions.

Darwin can set `PENDIN` when restoring canonical input. The harness excludes
this transient input-queue bit and compares the other flags, speeds and
applicable control characters. The Windows test separately uses a real console
and checks the console modes and cursor after normal exit. The POSIX and
Windows test coverage is different. [Darwin terminal definitions](https://raw.githubusercontent.com/apple-oss-distributions/xnu/main/bsd/sys/termios.h)

Synthetic terminal sequences are captured as escaped text in previews and
diagnostics. A strict ANSI allowlist checks frames for application-generated
color spans only. Stored record text survives JSON serialization. Secret
canaries in an excluded file and an eligible path with sensitive content were
absent from previews and handoffs. Exports publish complete content, reject
existing entries and use an explicit confirmation in the UI. On Windows
use a trusted destination parent because the standard-library pathname check
cannot pin the entire directory chain through publication.
[Threat model](../threat-model.md) · [Python filesystem API](https://docs.python.org/3.11/library/os.html#os.link)

## Performance and packaging

Measured on Linux x86-64 under WSL2, Python 3.14.4, Git 2.53.0, with four visible
CPUs. The 1,020-file workload contained 14,063 graph nodes and 1,011 resolved
import occurrences. New-process timings include interpreter startup and
freshness work. They use the host filesystem cache. The first sample is
recorded separately. In-memory and prechecked measurements exclude scanning.

| Operation | Median |
|---|---:|
| Initial analysis workload, separate scan processes | 492.35 ms |
| Freshness status, new process | 177.12 ms |
| Graph construction, prechecked snapshot | 68.14 ms |
| Map, new process / in memory | 239.37 / 7.25 ms |
| Search in memory | 52.51 ms |
| Trace in memory | 0.02 ms |
| Impact in memory | 1.81 ms |
| Resume, new process | 219.62 ms |
| Twenty navigation and render steps in memory | 2.18 ms |

The first Home frame on the small fixture took 83.90 ms. In a separate
installed-wheel run, the 1,020-file workload's median time to the first Home
frame was 196.05 ms across five CLI launches. The prechecked graph
allocated about 11.9 MiB at peak in `tracemalloc`, excluding the checked snapshot.
The process does not scan the repository on ordinary view navigation. Scheduled
freshness checks still read supported content to catch same-size edits.
[Raw measurements and sampling definitions](repository-intelligence-audit-measurements.json)

The wheel and source distribution were built from the audited package. Wheel
metadata declared Python 3.11+, MIT and no third-party runtime requirements.
The wheel, source distribution and editable install use separate virtual
environments. Runtime verification from outside the checkout includes the
continuity and exploration demos. Linux offline verification denies
`socket` and `connect` with an inherited seccomp filter and explicitly checks
that socket creation fails before running the installed CLI.

## Regression and native verification

The suite contains 55 tests, including the 45 pre-audit tests and ten new audit
regressions. The directory-descriptor race regression applies on POSIX.
The CI matrix builds and installs distributions and checks both demos on
Linux, macOS 26 Intel and Windows with Python 3.11 and 3.14. The workflow
also contains the real POSIX and Windows terminal checks. The initial native
audit exposed a portability error in the control-byte assertion. It now
normalizes structural CRLF line endings before checking for a raw carriage
return inside application data. A subsequent Windows attempt revealed that
CPython's directional console streams cannot open the screen buffer for
reading and writing together. The harness now obtains the console handles
directly from Win32 and passes the installed CLI separate input and output
descriptors. The corrected Windows console check passed on both Python
versions, including export and inspection of pending input after exit.
The POSIX capture harness detects complete rendered frames, including the
last styled row, before applying the escape allowlist.
[Windows 3.11 console evidence](https://github.com/ahvnavs/MindPort/actions/runs/50886558155/job/157071635644) ·
[Windows 3.14 console evidence](https://github.com/ahvnavs/MindPort/actions/runs/50886558155/job/157071635467)
[Initial audit run](https://github.com/ahvnavs/MindPort/actions/runs/50884860287)
[Native CI results by commit](https://github.com/ahvnavs/MindPort/actions/workflows/ci.yml) ·
[Repository history](https://github.com/ahvnavs/MindPort/commits/main/)

## Screenshots and limitations

Screenshots are rasterized from the audited pseudoterminal frames. The harness
checks interactive behavior before capture.

- [Repository](repository-audit-screenshots/repository.png)
- [Relationships](repository-audit-screenshots/relationships.png)
- [Timeline](repository-audit-screenshots/timeline.png)
- [Explicit export review](repository-audit-screenshots/export-review.png)
- [Light theme](repository-audit-screenshots/light.png)
- [Stale search](repository-audit-screenshots/stale.png)
- [Narrow terminal](repository-audit-screenshots/narrow.png)

Python imports are static inferences. Other languages have file-level
coverage. Impact is bounded and depends on the visible index. Between checks,
the explorer labels the last observed freshness. Terminal rendering approximates
grapheme widths and has no universal assistive-technology guarantee. Atomic
export requires hard-link support. An uncatchable termination can leave
private staging data or prevent terminal restoration.
