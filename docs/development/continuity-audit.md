# Independent continuity audit

The local checkout and tracking branch started at
`c4bb3aa15513f3abecd72b0b102cd21f8dac0888`. The audit used disposable Git
repositories, SQLite stores and synthetic canaries. It exercised the installed
CLI outside the source checkout.

## Confirmed defects

| Baseline finding | Correction and regression |
| --- | --- |
| Copying a local project ID into an artifact bypassed the foreign-project acknowledgment and allowed new history. | Treat identity and revision as unsigned claims. New matching-ID records require explicit unverified-source authorization. Exact same-project duplicates remain a no-op. |
| Budgeted exports could carry evidence whose linked checkpoint was omitted. Imports accepted unresolved references and preview dropped coverage information. | Declare selected-history scope and show omitted counts and dependencies before applying. Pack linked evidence only when its checkpoint fits. Reject unresolved or wrong-task dependencies, while accepting valid partial overlap. |
| A future-dated imported checkpoint outranked a newly appended local plan. | Choose locally appended progress first. Preserve imported timestamps and claims as separately attributed history. |
| A file ignored after task start was described as deleted even though it remained present. | Describe coverage entry explicitly. Require safe filesystem evidence of absence to label a path deleted. Continue to label exact-content rename matches as possible renames. |
| Verification text and exit code gave no indication of disagreement or which sampled source state the record referred to. | Preserve reported text and explicit exit-code classification independently. Capture revision and eligible fingerprint when available, distinguish source alignment, and always label imported evidence historical. |
| Previewing an import could upgrade a legacy store. Invalid legacy scan data could be carried forward. | Require explicit upgrade before a legacy dry run and validate existing project, notes and scan structure in the migration transaction. |
| Incomplete envelopes could omit the source revision or submit malformed history coverage. | Validate mandatory source revision and count types, reject non-finite JSON, and project only supported record fields. |

The state-machine regression covers all 20 state/action combinations, repeated
transitions, duplicate task titles, full IDs, terminal-state selection, and
nonmutation after invalid operations. Other tests exercise immutable checkpoint
output after task updates, concurrent checkpoint creation, atomic import
failures, simultaneous identical imports, and conflict revalidation after a dry
run. Versions 1 and 2 remain covered. The complete installed suite includes
35 tests, including the existing foundation and continuity regression suites.
A separate depth-one clone probe started a task from a detached, dirty baseline
with both staged and unstaged changes. Reset and rebase results matched the
independently prepared endpoint differences and known ancestry.

## Migration and privacy

Created a genuine schema 2 database using the independently accepted foundation
wheel. A read-only attempt and a process killed after staging a migration left
schema version, project identity, worktree binding, note and scan rows intact.
Three concurrent upgrades then converged on schema 3 and returned the same
project identity. SQLite integrity and foreign-key checks succeeded. An
unsupported schema 99 preserved its rows and version. The permanent regression
also checks rollback on a malformed legacy scan.

An imported canary placed in a forged source-fact section did not enter
resume context. Credential-shaped values in checkpoint and evidence input were
rejected without echoing the synthetic value. Repository and imported data
remain untrusted and portable observations are never promoted to local source
facts. Built and installed both Python distribution formats. Ran the continuity
demo and foundation retrieval benchmark under a Linux seccomp wrapper that
denied socket creation. The eight-query retrieval result matched the accepted
benchmark byte for byte.

## Independent relevance and scale

The [audit scenario](continuity-audit-scenario.py) set expectations for two
different tasks in one project. Authentication had to recover its criterion,
latest action, scoped decision and indexed symbol. Billing had to recover
its own decision while excluding the authentication history. Both passed.
The scenario also used two repositories sharing the name `ledger` with
divergent revisions, an independent linked worktree, a separate destination
decision, and a repeated cross-project import. IDs remained separated and the
transfer preview disclosed foreign identity, mismatched revision and omitted
checkpoint history.

The installed Linux run recorded 300 checkpoints in 26.261 seconds.
Five resumes were byte-identical, with a measured median of 0.104 seconds.
These are fixture timings including process and Git startup, not performance
guarantees. Resume still reads the bounded task history and independently
samples eligible source state. [Scale and relevance measurements](continuity-audit-measurements.json)

| Installed fixture | Eligible corpus | Markdown handoff | JSON handoff | JSON resume |
| --- | ---: | ---: | ---: | ---: |
| Three-session authentication transfer | 67,671 B | 5,717 B | 9,919 B | 10,030 B after import |
| Independent 300-checkpoint scenario | 11,354 B | 6,182 B | 7,455 B | 7,454 B |

The first fixture used a 12,288-byte budget and retained all four selected
history records through a separate store and local rescan. The scale fixture
used 8,192 bytes and disclosed 297 omitted checkpoints in resume. These are
serialized UTF-8 bytes. [Three-session measurements](continuity-audit-demo.json)

## Remaining limits

A portable handoff is a selection, not a recoverable copy of the whole
database. Import does not authenticate the author. Evidence alignment covers
only the bounded eligible snapshot and does not validate the reported result.
Static import edges and possible renames are hints. Shallow or rewritten Git
history can leave ancestry unavailable. Secret detection is heuristic and
downstream assistants may still be susceptible to prompt injection.
[Native CI runs](https://github.com/ahvnavs/MindPort/actions/workflows/ci.yml)
