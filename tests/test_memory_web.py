from pathlib import Path
import tempfile
import unittest

from app import create_app
from project_memory import note_version, read_note, remember


class MemoryWebTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Path(folder.name) / "workspace.db"
        self.app = create_app({"DATABASE": self.database, "TESTING": True, "OLLAMA_ENABLED": False})
        self.client = self.app.test_client()
        self.assertEqual(self.client.get("/memory").status_code, 200)
        with self.client.session_transaction() as session:
            self.token = session["csrf_token"]

    def post(self, path, **data):
        return self.client.post(path, data={"csrf_token": self.token, **data}, content_type="multipart/form-data")

    def test_browser_and_cli_share_local_notes(self):
        self.assertEqual(self.post("/memory/new", title="Deployment", body="Straße <example>").status_code, 303)
        self.assertEqual(self.post("/memory/new", title="Deployment", body="Should not replace").status_code, 400)
        response = self.post("/memory/search", query="STRASSE")
        self.assertIn(b"Deployment", response.data)
        self.assertIn(b"&lt;example&gt;", response.data)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn(b"No notes match", self.post("/memory/search", query="missing").data)

        version = note_version(read_note(self.database, 1))
        remember(self.database, "Deployment", "Changed by CLI")
        stale = self.post("/memory/1", action="save", version=version, body="Stale browser edit")
        self.assertEqual(stale.status_code, 409)
        self.assertIn(b"Changed by CLI", stale.data)

        restarted = create_app({"DATABASE": self.database, "TESTING": True}).test_client()
        self.assertIn(b"Changed by CLI", restarted.get("/memory/1").data)
        version = note_version(read_note(self.database, 1))
        self.assertEqual(self.post("/memory/1", action="save", version=version, body="Saved from browser").status_code, 303)
        current = read_note(self.database, 1)
        self.assertEqual(current["body"], "Saved from browser")
        self.assertEqual(self.post("/memory/1", action="delete", version=note_version(current)).status_code, 303)
        self.assertEqual(restarted.get("/memory/1").status_code, 404)

    def test_mutations_require_csrf_and_respect_note_size(self):
        self.assertEqual(self.client.post("/memory/new", data={"title": "No", "body": "Denied"}).status_code, 400)
        self.assertEqual(self.post("/memory/new", title="Full size", body="🙂" * 120_000).status_code, 303)
        self.assertEqual(self.post("/memory/new", title="Too large", body="x" * 120_001).status_code, 400)
        self.assertEqual(self.client.get("/memory/18446744073709551616").status_code, 404)
