# Architecture

`cli.py` validates commands and controls the local output destination.
`repository.py` discovers candidates through Git, reads eligible working-tree
files, parses Python ASTs, and resolves unique local import candidates.
`store.py` persists a versioned snapshot and independent engineering notes.
`context.py` ranks facts and notes and renders a portable brief.

A scan holds a SQLite writer transaction and independently checks the
observations again before replacing the previous snapshot. A status or context
command rescans fingerprints without semantic parsing to compare the current
state to the saved snapshot. Scans fully rebuild the index. Changed and
deleted files are reflected on the next successful scan.

Retrieval matches case-folded lexical terms with camel-case splitting.
Path and symbol matches score five per term, metadata three, and imports
two. A definition covering multiple query terms receives a bonus. References
from matching notes contribute a small boost. If a file matches at least
three terms, one-term results are suppressed unless referenced by matching
memory or by a static import from a strong result. Notes rank by distinct
matching terms. Paths and note IDs break ties. Rendering considers up to
32 notes, 64 files, and 24 symbols plus 24 imports per file. Notes are
considered before file groups. Items that cannot fit can be skipped in favor
of smaller items, with omissions counted. Serialization is measured with framing, escapes,
and the final newline included. No tokenizer or model is required.

## Task continuity

`continuity.py` owns lifecycle transitions, baseline capture and comparisons,
and append-only records. Task selection is independent of lifecycle state.
`task_cli.py` validates task commands and routes writes through immediate
SQLite transactions. `packs.py` composes the resume or handoff document from
task data and existing retrieval results. It budgets the final serialized UTF-8
artifact and validates supported data before import.

Comparisons use two bounded eligible manifests. Matching digests suggest a
rename only when the content is unique at both endpoints. Git can establish
baseline ancestry when relevant commits are available. Branched, rebased or
shallow history can leave ancestry unavailable. The engine continues to label
eligible endpoint differences without reconstructing missing history.
