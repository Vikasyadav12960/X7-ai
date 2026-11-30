"""Optional explanation through a fixed loopback Ollama endpoint."""

import http.client
import json
import threading
import urllib.request


OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
MODEL = "hermes3:latest"
TIMEOUT = 15.0
MAX_RESPONSE_BYTES = 65_536
MAX_EXPLANATION_LENGTH = 1_200
_MODEL_SLOT = threading.BoundedSemaphore()

_SYSTEM_PROMPT = (
    "Explain this URL scanner's fixed rule-based findings in at most three short sentences. "
    "Stay within the supplied indicators. Do not invent findings, guarantee safety, or change "
    "the score or verdict. End with one practical precaution for someone deciding what to do."
)

_ADVICE = {
    "safe": "Verify the sender and domain before opening an unexpected link.",
    "suspicious": "Verify the destination through a trusted source before opening the link.",
    "dangerous": "Avoid opening the link or entering information. Use the service's official address instead.",
}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _explain_with_ollama(score, verdict, reasons, model, timeout):
    payload = {
        "model": model,
        "system": _SYSTEM_PROMPT,
        "prompt": json.dumps({"score": score, "verdict": verdict, "indicators": list(reasons)}),
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": 160, "num_ctx": 2048},
    }
    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            raw_response = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw_response) > MAX_RESPONSE_BYTES:
            return None
        reply = json.loads(raw_response)
        explanation = reply.get("response") if isinstance(reply, dict) else None
        if isinstance(explanation, str):
            explanation = explanation.strip()
            if 0 < len(explanation) <= MAX_EXPLANATION_LENGTH:
                # JSON strings can contain lone UTF-16 surrogates that cannot
                # be written to the UTF-8 HTML response.
                explanation.encode("utf-8")
                return explanation
    except urllib.error.HTTPError as error:
        error.close()
    except (OSError, ValueError, RecursionError, http.client.HTTPException):
        pass
    return None


def analyze_url(score, verdict, reasons, *, enabled=False, model=MODEL, timeout=TIMEOUT):
    """Explain the existing result without sharing any submitted URL text."""
    fallback = _ADVICE[verdict]
    # Slow model requests should not occupy all serving threads.
    if enabled and _MODEL_SLOT.acquire(blocking=False):
        try:
            explanation = _explain_with_ollama(score, verdict, reasons, model, timeout)
        finally:
            _MODEL_SLOT.release()
        if explanation:
            return explanation, "ollama"
    return fallback, "rules"
