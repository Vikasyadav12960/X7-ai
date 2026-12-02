"""Local browser access to the same notes used by the memory CLI."""
from flask import Blueprint, abort, redirect, render_template, request, url_for

from project_memory import change_note, note_version, read_note, remember, search_memory


def create_memory_blueprint(database, csrf_token, validate_csrf):
    memory = Blueprint("memory", __name__, url_prefix="/memory")

    @memory.before_request
    def protect_forms():
        if request.method == "POST":
            request.max_content_length = 512 * 1024
            request.max_form_memory_size = 500 * 1024
            validate_csrf()

    def listing(query="", page=1, error=None, status=200):
        notes, more = search_memory(database, query, page)
        return render_template("memory.html", notes=notes, query=query, page=page, more=more,
                               csrf_token=csrf_token(), error=error), status

    def detail(note_id, error=None, status=200):
        note = read_note(database, note_id) if 0 < note_id < 2**63 else None
        if note is None:
            abort(404, "This note is no longer available.")
        return render_template("memory.html", note=note, version=note_version(note),
                               csrf_token=csrf_token(), error=error), status

    @memory.get("")
    def home():
        return listing()

    @memory.post("/search")
    def search():
        query = request.form.get("query", "").strip()
        page = request.form.get("page", 1, type=int)
        if len(query) > 180 or not 1 <= page <= 1_000_000:
            return listing(error="Enter a search up to 180 characters and a valid page number.", status=400)
        return listing(query, page)

    @memory.post("/new")
    def add_note():
        try:
            remember(database, request.form.get("title", "").strip(), request.form.get("body", ""), replace=False)
        except ValueError as error:
            return listing(error=str(error), status=400)
        return redirect(url_for("memory.home"), 303)

    @memory.get("/<int:note_id>")
    def show_note(note_id):
        return detail(note_id)

    @memory.post("/<int:note_id>")
    def update_note(note_id):
        if not 0 < note_id < 2**63:
            abort(404)
        action = request.form.get("action")
        if action not in {"save", "delete"}:
            abort(400, "Choose save or delete.")
        body = request.form.get("body", "") if action == "save" else None
        try:
            change_note(database, note_id, request.form.get("version", ""), body)
        except ValueError as error:
            return detail(note_id, error=str(error), status=409)
        endpoint = url_for("memory.home") if body is None else url_for("memory.show_note", note_id=note_id)
        return redirect(endpoint, 303)

    return memory
