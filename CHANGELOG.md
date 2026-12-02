# Changelog

## Unreleased

- Removed conflict markers from Git ignore rules and made the standard requirements file point to the verified runtime dependencies.
- Made version 1 memory exports atomic and bounded. Malformed or oversized imports leave existing notes intact.
- Bounded scan history export memory usage and made database outages visible in the scanner.
- Restricted scanner explanations to models advertised by the local Ollama runtime without remote metadata.
- Added a local project-memory explorer with Unicode-aware search, shared CLI storage, and stale-edit checks.
- Moved the default SQLite path into per-user application storage with a one-time copy of an existing checkout database.
