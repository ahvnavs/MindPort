# Switch coding assistants while keeping task context

MindPort preserves project knowledge and evidence that you choose to record.
An agent can read the handoff as a document, independently of its own session
state and private conversation history.

## Record the work

```sh
mindport init
mindport scan
mindport task start "Handle session expiry" --goal "Reject expired sessions" \
  --criterion "Add a regression test at the expiry boundary" --file observatory/auth.py
mindport task decision "Enforce expiry in authentication before routing"
mindport checkpoint --summary "Added the expiry comparison" --unfinished "Test the exact boundary"
mindport evidence --command "python -m unittest" --outcome "Developer reports 12 tests passed" --exit-code 0
```

The checkpoint stores your account of progress, the observed eligible working
tree and revision, and index freshness. It provides no file restoration.
MindPort stores the test claim without executing the command.

## Continue in a fresh session

```sh
mindport task show
mindport resume
mindport scan
mindport handoff --out task-handoff.md
```

Give the new assistant the inspected Markdown document. A stale index
withholds indexed file facts until a new scan succeeds. Repository changes since
the task baseline describe observed endpoints, regardless of who edited them.

## Transfer task memory to another checkout

```sh
mindport handoff --format json --out task-handoff.json
mindport inspect-pack task-handoff.json
```

In the destination checkout:

```sh
mindport init
mindport import-pack task-handoff.json --dry-run
mindport import-pack task-handoff.json --apply --allow-other-project
mindport task select TASK_ID
mindport scan
mindport resume
```

Review the project identity, source revision and proposed records before
applying. Different checkouts have distinct local project IDs. Imported
history retains its imported provenance, and a local scan supplies current
repository facts. Existing conflicting records are protected. Imports carry
selected records within the source byte budget, so check the export coverage
if history appears incomplete.
