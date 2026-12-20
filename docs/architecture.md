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
Path matches score five per term, symbols four, metadata three, and imports
two. Notes rank by distinct matching terms. Paths and note IDs break ties.
Notes are considered before file groups. Items that cannot fit can be skipped
in favor of smaller items. Serialization is measured with framing, escapes,
and the final newline included. No tokenizer or model is required.
