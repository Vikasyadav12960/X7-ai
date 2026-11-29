# X7 AI

X7 AI is a local URL risk scanner built with Python, Flask, and SQLite. Paste a link to see a score from 0 to 100 and the signals behind it. The scanner examines the URL text without opening the destination.

> This guide covers the app on `main`. The [updated release branch](https://github.com/Vikasyadav12960/X7-ai/tree/codex/x7-ai-release) has a redesigned scanner, origin-only history, opt-in Ollama explanations, and automated tests. [Read the release setup guide](https://github.com/Vikasyadav12960/X7-ai/blob/codex/x7-ai-release/README.md).

## Quick start

Install Python 3.10 or newer and Git, then clone the project.

```sh
git clone https://github.com/Vikasyadav12960/X7-ai.git
cd X7-ai
```

### Windows PowerShell

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m flask --app app --no-debug run --host 127.0.0.1 --port 5000
```

### macOS and Linux

```sh
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
./venv/bin/python -m flask --app app --no-debug run --host 127.0.0.1 --port 5000
```

Open [X7 AI on localhost](http://127.0.0.1:5000), enter `https://example.com`, and select **Check link**. Press Ctrl+C in the terminal to stop the app.

## How scoring works

| Risk score | Verdict |
| --- | --- |
| 0–29 | Safe |
| 30–59 | Suspicious |
| 60–100 | Dangerous |

The rules look for signals such as IP addresses in place of domain names, link shorteners, lookalike domain names, and common phishing terms. A **Safe** verdict means the score fell below 30. The app evaluates URL text and does not check page content, redirects, or live reputation, so verify unexpected links through a trusted source.

## Optional Ollama explanations

The scanner can score links on its own. For an explanation, [install Ollama](https://ollama.com/), start its local service, and download Hermes 3.

```sh
ollama pull hermes3
```

The app automatically tries `hermes3:latest` at `127.0.0.1:11434` for each scan. If the service or model is unavailable, the rule-based score and verdict remain available. The model explains the result while the rules calculate the score and verdict.

## Scan history and privacy

On `main`, the app stores the **full submitted URL**, score, verdict, and detected signals in `x7.db` and includes the full URL in the local Ollama request. The page shows the 10 most recent scans. Avoid submitting URLs that contain passwords, access tokens, or other private values. The database file is ignored by Git.

## License

X7 AI is released under the [MIT License](LICENSE).
