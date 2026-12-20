# Milestone 001

Validated on 2026-12-20 with Python 3.14.4, Git 2.53.0, and SQLite 3.46.1
on Linux. Built `mindport-0.1.0-py3-none-any.whl`, installed it into a clean
virtual environment with `pip --no-index`, and ran the installed entry point.
All five subprocess integration tests passed against the installed wheel.
The CI workflow defines Python 3.11 and 3.14 jobs on Linux, macOS, and Windows.
Only the local Linux/Python 3.14 run was exercised for this milestone.

## Implementation

The standard-library Python package provides the complete local CLI.
Git discovers files and supplies index and revision data. Python ASTs provide
definitions and import locations. SQLite uses a transactional, versioned
repository snapshot and a separate notes table. Lexical retrieval selects files,
symbols, imports, and user notes with match reasons and an exact byte budget.

- `src/mindport/` contains the CLI, scanner, storage, and retrieval modules.
- `tests/` exercises subprocess CLI behavior and adverse cases.
- `examples/demo.py` recreates the synthetic project and verifies both handoff formats.
- `docs/` contains the product definition, engineering contracts, threat model, research, and roadmap.
- `.github/workflows/ci.yml` defines the platform and Python version matrix.

## Installed demonstration

Run `python examples/demo.py` with the installed CLI on PATH. The demo
initialized a disposable Git repository, scanned it, recorded a decision and
unfinished task, added a known problem, edited three files, detected staleness,
and rescanned. A fresh Python process with a separate state directory read the
JSON export outside the checkout and recovered the task, all three note kinds,
and references to `auth/refresh.py`, `docs/authentication.md`,
`tests/test_refresh.py`, and `auth/cache.py`. The preview showed
`RefreshError`, `refresh_token`, and the derived import edge to the cache.

| Measured artifact | Bytes |
| --- | ---: |
| Initial eligible corpus, 10 files | 58,506 |
| Updated eligible corpus, 10 files | 58,580 |
| JSON task context | 3,374 |
| Markdown handoff | 2,652 |
| Version 1 JSON handoff | 3,374 |

The exports fit within 4,096 bytes. Two context requests returned
byte-identical output. The demo verified that the excluded `.env` value and
the checkout's absolute path were absent. These measurements describe the
synthetic project used for this run.

## Review boundaries

The [competitive research](competitive-landscape.md) found precedent for
repository maps, packing, indexed code search, and portable handoffs.
MindPort's focus is combining a freshness-checked Git/AST snapshot with
separately attributed notes and reproducible local retrieval.

Python is the only language with semantic indexing. The scanner fully rebuilds
on scan. Freshness applies to the bounded eligible corpus. Static import edges
are candidates, and secret filtering uses heuristics. See the
[threat model](threat-model.md) and [storage contract](contracts.md).

Verified the existing empty GitHub repository under the authenticated
`ahvnavs` account. The requested milestone is delivered as a local Git commit.

**MINDPORT FOUNDATION AND INTELLIGENCE VERTICAL SLICE READY FOR INDEPENDENT REVIEW**
