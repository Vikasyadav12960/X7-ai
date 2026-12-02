# X7 architecture

X7 is a single-user Flask application bound to `127.0.0.1`. The scanner and project memory share a per-user SQLite file and use independent tables. `db.py` copies a legacy checkout database on first use through SQLite's backup API. Change the file with `X7_DATABASE`. The memory CLI also accepts `--database`.

## Implemented

| Layer | Implementation |
| --- | --- |
| Scanner | `checker.py` validates and scores URL text. `db.py` stores only origins and migrates legacy scan URLs. |
| Local inference | `ai.py` optionally asks an installed local Ollama model to explain rule-generated indicators. Scanner inputs and project notes stay out of that request. |
| Ingestion and storage | `project_memory.py` saves explicit UTF-8 text or Markdown as project notes. Browser forms and the CLI use the same SQLite table. |
| Retrieval | Browser search matches Unicode-case-insensitive substrings in titles and text, with 20 results per page. |
| Transfer | Version 1 JSON imports merge by title in one transaction. Exports contain current note titles and bodies and are written without replacing existing files. |
| Browser | `app.py` serves the scanner. `memory_web.py` serves the note explorer and checks the current note before editing or deleting it. Both use CSRF protection and no-store responses. |

## Remaining engine work

Broader ingestion, isolated project workspaces, revision history, contradiction review, semantic retrieval, context compilation, a multi-provider chat gateway, and evaluation and diagnostics remain separate development tasks on this branch. The portable notes already work across models through manual export and import. Persistence and retrieval leave model weights unchanged.
