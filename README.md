# X7 AI

X7 AI is a local URL risk checker. Paste a link to see a risk score, the signals behind it, and your recent scans. The scanner examines the text you submit and works offline once its Python dependencies are installed.

## Current release

The redesigned scanner is on `main`. You can review and clear recent scans or download the full history as JSON. History keeps only the URL origin. Local explanations are available through Ollama when you opt in.

An earlier release and history export passed 14 automated checks, including tests for redacting older scans and exporting more than the ten rows shown on screen. [View the verification run](https://github.com/Vikasyadav12960/X7-ai/actions/runs/46363192084).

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

## Run the local release server

After installing the runtime requirements, start Waitress from the project directory. It calls the same application factory as the development server. Keep it bound to loopback for single-user access.

```powershell
.\venv\Scripts\waitress-serve.exe --listen=127.0.0.1:5000 --call app:create_app
```

On macOS or Linux use `./venv/bin/waitress-serve` with the same arguments. Open [the local scanner](http://127.0.0.1:5000). Stop the process with Ctrl+C before moving or backing up the database.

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

Ollama receives the score, classification, and rule-generated indicators at `127.0.0.1:11434`. The rules determine the result in every case. If Ollama is unavailable, the app provides an explanation from the rules.

## History and local configuration

X7 AI keeps scan history in the local SQLite database and shows the ten most recent scans. It records the URL origin (scheme, host, and optional port), the score, the classification, the indicators, and the scan time. URL credentials, paths, query strings, and fragments are discarded from history. The app redacts legacy history when it opens an existing database. Use **Clear history** in the app to remove all saved scans. Existing database backups retain the data they contained when created.

Select **Download history (JSON)** to save a copy of every saved scan, newest first. The file includes the same origins and rule results stored in SQLite. Keep the download private if the domains you scan are sensitive.

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `X7_DATABASE` | `x7.db` in the project directory | Use a different SQLite file. |
| `X7_ENABLE_OLLAMA` | Disabled | Set to `1` to enable model explanations. |
| `X7_OLLAMA_MODEL` | `hermes3:latest` | Select an installed local Ollama model. |
| `X7_OLLAMA_TIMEOUT` | `15` seconds | Set an Ollama request timeout greater than zero and up to 120 seconds. |

The bundled server binds to `127.0.0.1:5000` with Flask debug mode off. It is intended for single-user local use. Keep both X7 AI and Ollama on loopback. Anyone who can access the X7 AI instance can access its scan history.

## Portable project memory

Save project decisions or context as named notes, then export them as a UTF-8 JSON handoff. You can attach the handoff to a chat with another model or import it into X7 on another machine. The command stores notes locally in SQLite. It makes no model calls and the handoff contains only the notes you entered, without scan history.

After the quick start setup, run these commands from the project directory in PowerShell. On macOS or Linux, use `./venv/bin/python` and the equivalent file paths.

```powershell
.\venv\Scripts\python.exe project_memory.py remember "Deployment notes" .\deployment.txt
.\venv\Scripts\python.exe project_memory.py export .\x7-handoff.json
.\venv\Scripts\python.exe project_memory.py --database .\restored.db import .\x7-handoff.json
```

Use a UTF-8 text or Markdown file for each note. Running `remember` again with the same title updates that note. Export requires a new filename. Import adds missing titles, skips identical notes, and cancels the whole import if a title has different text. Memory uses `X7_DATABASE` or the same default `x7.db` as the scanner, unless you pass `--database`. Review the plain-text handoff before sharing it with another model.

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

## Contributing

Keep each commit focused on one logical change. Include the tests and documentation that explain that change in the same commit.
