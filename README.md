# X7 AI

X7 AI runs a local URL risk scanner and a project-memory workspace. Use the scanner to inspect a link offline. Open **Project memory** to save, find, edit, and delete notes in the same SQLite database used by the memory CLI.

## Current release

You can review and clear recent scans or download the full history as JSON. History keeps only the URL origin. Ollama explanations use an installed local model when you opt in. See [CHANGELOG.md](CHANGELOG.md) for changes and [ARCHITECTURE.md](ARCHITECTURE.md) for implemented behavior and remaining work.

## Quick start

Use Python 3.10 or later. From the project directory, create a virtual environment, install the dependencies, and run the app.

**Windows PowerShell**

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements-runtime.txt
.\venv\Scripts\python.exe app.py
```

**macOS or Linux**

```sh
python3 -m venv venv
./venv/bin/python -m pip install -r requirements-runtime.txt
./venv/bin/python app.py
```

Open [X7 AI on localhost](http://127.0.0.1:5000) and try `https://example.com`. Press Ctrl+C in the terminal to stop the server.

## Reading a result

Paste an HTTP or HTTPS URL up to 2,048 characters long. If you omit the scheme, the scanner assumes HTTPS.

| Score | Classification |
| --- | --- |
| 0–29 | Low risk |
| 30–59 | Suspicious |
| 60–100 | High risk |

The rules look for signals such as IP addresses in place of domain names, known shorteners, brand names on unfamiliar domains, and words commonly seen in phishing links. Each result lists the signals that contributed to its score. These are heuristics, so both false alarms and missed threats are possible. A low score indicates few or no matching signals. For sensitive actions, verify the destination through a trusted source.

X7 AI analyzes URL text without visiting the destination, resolving its domain, following redirects, or checking live reputation. Shortened links remain shortened.

## Optional local explanations

Install Ollama, start it, and download the default local Hermes 3 model. If the Ollama service is already running, proceed straight to the model download. [Ollama quickstart](https://docs.ollama.com/quickstart) · [Hermes 3 model](https://ollama.com/library/hermes3)

```sh
ollama pull hermes3
```

If Ollama is installed but its service is stopped, run `ollama serve` in a separate terminal before downloading the model or starting X7 AI.

Set `X7_ENABLE_OLLAMA=1` before starting X7 AI.

```powershell
$env:X7_ENABLE_OLLAMA = "1"
.\venv\Scripts\python.exe app.py
```

```sh
X7_ENABLE_OLLAMA=1 ./venv/bin/python app.py
```

Ollama receives the score, classification, and rule-generated indicators at `127.0.0.1:11434` after X7 verifies that the selected model appears in Ollama's local inventory without an upstream host or model. The rules determine the result in every case. Missing or remote models fall back to the rules. For server-wide cloud controls, see the [Ollama cloud settings](https://docs.ollama.com/cloud).

## History and local configuration

X7 AI keeps scan history in the local SQLite database and shows the ten most recent scans. It records the URL origin (scheme, host, and optional port), the score, the classification, the indicators, and the scan time. URL credentials, paths, query strings, and fragments are discarded from history. The app redacts legacy history when it opens an existing database. Use **Clear history** in the app to remove all saved scans. Existing database backups retain the data they contained when created.

Select **Download history (JSON)** to save a copy of every saved scan, newest first. The file includes the same origins and rule results stored in SQLite. Keep the download private if the domains you scan are sensitive.

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `X7_DATABASE` | Per-user X7 data directory | Use a different SQLite file. `X7_DB_PATH` is accepted as a fallback. |
| `X7_ENABLE_OLLAMA` | Disabled | Set to `1` to enable model explanations. |
| `X7_OLLAMA_MODEL` | `hermes3:latest` | Select an installed local Ollama model. |
| `X7_OLLAMA_TIMEOUT` | `15` seconds | Set an Ollama request timeout greater than zero and up to 120 seconds. |

The bundled server binds to `127.0.0.1:5000` with Flask debug mode off. It is intended for single-user local use. Keep both X7 AI and Ollama on loopback. Anyone who can access the X7 AI instance can access its scan history.

X7 defaults to `%LOCALAPPDATA%\X7\x7.db` on Windows, `~/Library/Application Support/X7/x7.db` on macOS, and `$XDG_DATA_HOME/x7/x7.db` (usually `~/.local/share/x7/x7.db`) on Linux. If this file is missing and the checkout contains an older `x7.db`, X7 copies it using SQLite's backup API. After verifying the copy, you can move the old file out of a synced checkout into private storage.

## Portable project memory

Open **Project memory** at `/memory` to browse or search saved notes. Open a note to edit or delete it. If a CLI update changes the note while the browser is open, the browser asks you to review the current content before saving. The workspace and CLI share the same SQLite notes and work offline.

Use the CLI to export a UTF-8 JSON handoff. Review it before attaching it to an external assistant, or import it into another X7 database. The handoff includes only project notes. X7 makes no model calls during memory operations.

After the quick start setup, run these commands from the project directory in PowerShell. On macOS or Linux, use `./venv/bin/python` and the equivalent file paths.

```powershell
.\venv\Scripts\python.exe project_memory.py remember "Deployment notes" .\deployment.txt
.\venv\Scripts\python.exe project_memory.py export .\x7-handoff.json
.\venv\Scripts\python.exe project_memory.py --database .\restored.db import .\x7-handoff.json
```

Use a UTF-8 text or Markdown file for each note. Running `remember` again with the same title updates that note. Notes allow up to 120,000 characters. Export requires a new filename and publishes a complete file once writing succeeds. Version 1 handoffs support up to 16 MiB. Import adds missing titles, skips identical notes, and cancels the whole import if a title has different text. Memory uses the same configured database as the scanner unless you pass `--database`. Keep exports and private input files outside source control, or put them in the ignored `private/` directory.

## Run the tests

The tests use temporary data and mock Ollama. Run them with the same virtual environment you created during setup.

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

```sh
./venv/bin/python -m unittest discover -s tests -v
```

## License

X7 AI is released under the [MIT License](LICENSE).
