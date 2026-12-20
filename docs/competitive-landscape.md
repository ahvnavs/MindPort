# Competitive landscape

- Aider builds concise repository maps containing important symbols and ranks the map for coding context. [Aider repository map](https://aider.chat/docs/repomap.html)
- Repomix packages repositories into AI-oriented formats and provides include, ignore and compression controls. [Repomix](https://repomix.com/)
- AGENTS.md provides a shared convention for repository instructions. Claude Code also supports project instructions and automatic memory. [AGENTS.md](https://agents.md/), [Claude Code documentation](https://code.claude.com/docs/en/memory)
- Zoekt indexes source for trigram-based text search. [Zoekt](https://github.com/sourcegraph/zoekt)
- Agent Handoff transfers active work between agents in Markdown. Ryujin Labs' toolkit also offers deterministic context generation, CLI tooling, and a structured handoff. [Agent Handoff](https://github.com/jensvanbellen/agent-handoff), [agents-handoff](https://github.com/Ryujin-Labs/agents-handoff)

MindPort combines a persistent local Git/AST snapshot, freshness checks,
separately attributed engineering notes, and deterministic task retrieval in a
standalone CLI. This combination is its product focus. Repository maps, local
indexing, and portable handoffs all have prior art.

The PyPI JSON endpoint for normalized `mindport` returned HTTP 404 when checked
on 2026-12-20. The authenticated `ahvnavs/MindPort` GitHub repository existed
and was empty. The PyPI check establishes point-in-time availability and does
not reserve the name. [PyPI endpoint](https://pypi.org/pypi/mindport/json), [GitHub repository](https://github.com/ahvnavs/MindPort)
