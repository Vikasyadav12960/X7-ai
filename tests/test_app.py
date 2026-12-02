from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app import create_app


class ScanAppTests(unittest.TestCase):
    def setUp(self):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.database = Path(temporary_directory.name) / "history.db"
        self.config = {
            "DATABASE": str(self.database),
            "OLLAMA_ENABLED": False,
            "SECRET_KEY": "isolated-test-key",
            "TESTING": True,
        }
        self.app = create_app(self.config)
        self.client = self.app.test_client()

    def csrf_token(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as session:
            return session["csrf_token"]

    def read_history(self, database=None):
        with closing(sqlite3.connect(database or self.database)) as connection:
            return connection.execute(
                "SELECT url, verdict, score FROM scans ORDER BY id"
            ).fetchall()

    def test_rule_based_scan_persists_only_origin_and_never_opens_a_connection(self):
        token = self.csrf_token()
        submitted_url = (
            "https://demo-user:demo-password@example.com/private-path"
            "?session=private-query#private-fragment"
        )

        with patch("socket.create_connection", side_effect=AssertionError("Network access")):
            response = self.client.post("/", data={"url": submitted_url, "csrf_token": token})

        self.assertEqual(response.status_code, 200)
        result_page = response.get_data(as_text=True)
        self.assertIn("example.com", result_page)
        self.assertEqual(self.read_history()[0][0], "https://example.com")
        history_page = self.client.get("/").get_data(as_text=True)
        for private_component in (
            "demo-user", "demo-password", "private-path", "private-query", "private-fragment"
        ):
            self.assertNotIn(private_component, result_page)
            self.assertNotIn(private_component, history_page)

    @patch("urllib.request.build_opener")
    def test_optional_ollama_explanation_receives_no_submitted_url(self, build_opener):
        self.app.config["OLLAMA_ENABLED"] = True
        open_request = build_opener.return_value.open
        open_request.side_effect = [io.BytesIO(b'{"models":[{"name":"hermes3:latest"}]}'),
                                    io.BytesIO(b'{"response": "Check the source of the link."}')]
        response = self.client.post(
            "/",
            data={
                "url": "https://example.org/private-login?token=private-token",
                "csrf_token": self.csrf_token(),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("Check the source of the link.", response.get_data(as_text=True))
        request = open_request.call_args.args[0]
        payload = json.dumps(json.loads(request.data))
        for private_component in ("example.org", "private-login", "private-token"):
            self.assertNotIn(private_component, payload)
        self.assertIn("login", payload)

    def test_invalid_input_is_not_saved(self):
        response = self.client.post("/", data={"url": "https://[", "csrf_token": self.csrf_token()})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.read_history(), [])

    def test_export_downloads_all_origins_without_changing_history(self):
        token = self.csrf_token()
        for index in range(11):
            response = self.client.post("/", data={
                "url": f"https://example{index}.org/private-path?token=private-value",
                "csrf_token": token,
            })
            self.assertEqual(response.status_code, 200)

        rejected = self.client.post("/history/export")
        self.assertEqual(rejected.status_code, 400)
        response = self.client.post("/history/export", data={"csrf_token": token}, buffered=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertEqual(response.json["version"], 1)
        self.assertEqual([scan["origin"] for scan in response.json["scans"]],
                         [f"https://example{i}.org" for i in reversed(range(11))])
        self.assertNotIn("private-", response.get_data(as_text=True))
        self.assertEqual(len(self.read_history()), 11)

    def test_scan_and_clear_require_a_valid_csrf_token(self):
        token = self.csrf_token()
        rejected_scan = self.client.post("/", data={"url": "https://example.com/"})
        self.assertEqual(rejected_scan.status_code, 400)
        self.assertEqual(self.read_history(), [])

        scan = self.client.post("/", data={"url": "https://example.com/", "csrf_token": token})
        self.assertEqual(scan.status_code, 200)
        rejected_clear = self.client.post("/history/clear", data={"csrf_token": "wrong-token"})
        self.assertEqual(rejected_clear.status_code, 400)
        self.assertEqual(len(self.read_history()), 1)

        cleared = self.client.post(
            "/history/clear", data={"csrf_token": self.csrf_token()}, follow_redirects=True
        )
        self.assertEqual(cleared.status_code, 200)
        self.assertEqual(self.read_history(), [])

    def test_export_database_error_returns_unavailable_instead_of_empty_history(self):
        token = self.csrf_token()
        with patch("app.scan_rows", side_effect=sqlite3.OperationalError("unavailable")):
            response = self.client.post("/history/export", data={"csrf_token": token})
        self.assertEqual(response.status_code, 503)
        self.assertIn(b"Scan history is temporarily unavailable", response.data)
        self.assertNotIn(b"No scans yet", response.data)

    def test_legacy_history_is_redacted_and_keeps_assessment_after_restart(self):
        legacy_database = self.database.with_name("legacy.db")
        with closing(sqlite3.connect(legacy_database)) as connection:
            with connection:
                connection.execute(
                    """
                    CREATE TABLE scans (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        url TEXT NOT NULL,
                        verdict TEXT NOT NULL,
                        score INTEGER NOT NULL,
                        reasons TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                connection.execute(
                    "INSERT INTO scans (url, verdict, score, reasons) VALUES (?, ?, ?, ?)",
                    (
                        "https://demo:secret@example.org/private?token=value#fragment",
                        "suspicious",
                        35,
                        "Old assessment",
                    ),
                )

        app_on_restart = create_app({**self.config, "DATABASE": str(legacy_database)})

        self.assertEqual(self.read_history(legacy_database), [("https://example.org", "suspicious", 35)])
        page = app_on_restart.test_client().get("/").get_data(as_text=True)
        self.assertIn("example.org", page)
        self.assertNotIn("token=value", page)
