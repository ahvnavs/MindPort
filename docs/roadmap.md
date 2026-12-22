# Development roadmap

The foundation milestone delivers the local CLI, bounded scan, notes, and
portable handoff. Future evaluation can focus on ranking quality, reproducible
performance across larger repositories, additional parser coverage, and
migration and backup tools. Integration work can follow once the evidence and
export contracts have stabilized.

The continuity milestone adds task scope, historical checkpoints, attributed
verification, and explicitly imported portable task memory. Future work can
evaluate retrieval on longer task histories and inspect interoperability of the
portable schema before integrating it with any specific agent.

The repository explorer milestone adds indexed maps, unified code and memory
search, directional import exploration, bounded impact analysis and a local
terminal interface. The review checkpoint focuses on resolver accuracy and
coverage, terminal behavior across hosts, and the measured cost of refreshing
larger repositories. The independent audit verifies graph topology, retrieval,
terminal behavior, and export publication against a separate fixture.
The agent-integration review checkpoint adds local MCP access and cross-client
handoff guidance while keeping MindPort independent of model providers. The
current scope is read-only tools and local stdio; native model behavior is not
claimed from configuration compatibility alone. Further language semantics,
websites and published release artifacts remain separate work. [Independent
audit](development/repository-intelligence-audit.md) · [Agent integration
guide](mcp-integration.md)
