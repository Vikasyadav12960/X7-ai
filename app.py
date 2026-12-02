"""X7 AI's local Flask application."""

import os
import secrets
import sqlite3
from tempfile import SpooledTemporaryFile

from flask import Flask, abort, flash, get_flashed_messages, redirect, render_template, request, send_file, session, url_for

from ai import MODEL, TIMEOUT, analyze_url
from checker import MAX_URL_LENGTH, InvalidURL, scan_url
from db import clear_scans, configured_database, get_recent_scans, init_db, save_scan, scan_rows
from memory_web import create_memory_blueprint


MAX_FORM_BYTES = 32_768
_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "font-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=None,
        SECRET_KEY=secrets.token_hex(32),
        TRUSTED_HOSTS=["127.0.0.1", "localhost"],
        SESSION_COOKIE_NAME="x7_session",
        SESSION_COOKIE_SAMESITE="Strict",
        MAX_CONTENT_LENGTH=MAX_FORM_BYTES,
        MAX_FORM_MEMORY_SIZE=MAX_FORM_BYTES,
        MAX_FORM_PARTS=8,
        OLLAMA_ENABLED=os.getenv("X7_ENABLE_OLLAMA") == "1",
        OLLAMA_MODEL=os.getenv("X7_OLLAMA_MODEL") or MODEL,
        OLLAMA_TIMEOUT=os.getenv("X7_OLLAMA_TIMEOUT", str(TIMEOUT)),
    )
    if test_config:
        app.config.update(test_config)
    try:
        timeout = float(app.config["OLLAMA_TIMEOUT"])
        if not 0 < timeout <= 120:
            raise ValueError
    except (TypeError, ValueError) as error:
        raise ValueError("X7_OLLAMA_TIMEOUT must be greater than 0 and at most 120 seconds.") from error
    app.config["OLLAMA_TIMEOUT"] = timeout

    database = app.config["DATABASE"] or configured_database()
    app.config["DATABASE"] = database
    init_db(database)

    def csrf_token():
        token = session.get("csrf_token")
        if not token:
            token = session["csrf_token"] = secrets.token_urlsafe(32)
        return token

    def page(*, result=None, error=None, status=200, include_history=True):
        scans = get_recent_scans(database=database) if include_history else []
        notices = get_flashed_messages()
        return render_template(
            "index.html",
            result=result,
            scans=scans,
            history_available=include_history,
            error=error,
            notice=notices[0] if notices else None,
            csrf_token=csrf_token(),
            max_url_length=MAX_URL_LENGTH,
            ai_enabled=app.config["OLLAMA_ENABLED"],
        ), status

    def validate_csrf():
        expected = session.get("csrf_token")
        provided = request.form.get("csrf_token", "")
        if not expected or not secrets.compare_digest(expected.encode(), provided.encode()):
            abort(400, "This form expired or could not be verified. Reload the page and try again.")

    app.register_blueprint(create_memory_blueprint(database, csrf_token, validate_csrf))

    @app.get("/")
    def index():
        return page()

    @app.post("/")
    def submit_scan():
        validate_csrf()
        try:
            scan = scan_url(request.form.get("url", ""))
        except InvalidURL as error:
            return page(error=str(error), status=400)

        save_scan(scan.url, scan.verdict, scan.score, scan.reasons, database=database)
        explanation, source = analyze_url(
            scan.score,
            scan.verdict,
            scan.reasons,
            enabled=app.config["OLLAMA_ENABLED"],
            model=app.config["OLLAMA_MODEL"],
            timeout=app.config["OLLAMA_TIMEOUT"],
        )
        return page(result={
            "url": scan.url,
            "score": scan.score,
            "verdict": scan.verdict,
            "reasons": scan.reasons,
            "ai_analysis": explanation,
            "ai_source": source,
        })

    @app.post("/history/clear")
    def clear_history():
        validate_csrf()
        clear_scans(database=database)
        flash("Scan history cleared.")
        return redirect(url_for("index", _anchor="history"), code=303)

    @app.post("/history/export")
    def export_history():
        validate_csrf()
        output = SpooledTemporaryFile(max_size=256 * 1024, mode="w+b")
        try:
            output.write(b'{"version":1,"scans":[')
            with scan_rows(database=database) as rows:
                for index, scan in enumerate(rows):
                    if index:
                        output.write(b",")
                    output.write(app.json.dumps({
                        "origin": scan["url"],
                        "score": scan["score"],
                        "verdict": scan["verdict"],
                        "indicators": scan["reasons"].split(" | ") if scan["reasons"] else [],
                        "created_at_utc": scan["created_at"],
                    }).encode("utf-8"))
            output.write(b"]}\n")
            output.seek(0)
            return send_file(output, mimetype="application/json", as_attachment=True,
                             download_name="x7-scan-history.json")
        except OSError:
            output.close()
            abort(503, "The history download could not be prepared. Check available disk space.")
        except BaseException:
            output.close()
            raise

    @app.errorhandler(400)
    def bad_request(error):
        if request.url_rule is None:
            return "Bad request.", 400
        return page(error=error.description, status=400)

    @app.errorhandler(413)
    def request_too_large(error):
        return page(error="The submitted form is too large.", status=413)

    @app.errorhandler(sqlite3.Error)
    def history_unavailable(error):
        app.logger.error("Scan history could not be accessed (%s).", type(error).__name__)
        return page(
            error="Local scan history is unavailable. Check the database and try again.",
            status=503,
            include_history=False,
        )

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = _CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False, threaded=True)
