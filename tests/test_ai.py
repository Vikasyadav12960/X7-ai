import io
import json
import unittest
from unittest.mock import patch
from urllib.error import URLError

from ai import analyze_url


class OllamaTests(unittest.TestCase):
    @patch("urllib.request.build_opener")
    def test_disabled_ollama_uses_rule_explanation_without_building_a_client(self, build_opener):
        explanation, source = analyze_url(35, "suspicious", ["Rule indication"], enabled=False)

        self.assertEqual(source, "rules")
        self.assertTrue(explanation)
        build_opener.assert_not_called()

    @patch("urllib.request.build_opener")
    def test_enabled_ollama_sends_only_rule_output_to_local_endpoint(self, build_opener):
        open_request = build_opener.return_value.open
        open_request.side_effect = [io.BytesIO(b'{"models":[{"name":"local-test:latest"}]}'),
                                    io.BytesIO(b'{"response": "Check the source of the link."}')]

        explanation, source = analyze_url(
            35, "suspicious", ["Rule indication"], enabled=True, model="local-test", timeout=2
        )

        self.assertEqual((explanation, source), ("Check the source of the link.", "ollama"))
        request = open_request.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/generate")
        self.assertEqual(request.get_method(), "POST")
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "local-test")
        self.assertFalse(payload["stream"])
        self.assertIn("Rule indication", json.dumps(payload))

    @patch("urllib.request.build_opener")
    def test_unavailable_or_invalid_ollama_response_falls_back_to_rules(self, build_opener):
        open_request = build_opener.return_value.open
        cases = (
            URLError("Ollama unavailable"),
            b"invalid JSON",
            b'{"response": []}',
            b'{"response": ""}',
        )
        for case in cases:
            with self.subTest(case=case):
                open_request.side_effect = [io.BytesIO(b'{"models":[{"name":"hermes3:latest"}]}'),
                                            case if isinstance(case, URLError) else io.BytesIO(case)]
                explanation, source = analyze_url(35, "suspicious", ["Rule indication"], enabled=True)

                self.assertEqual(source, "rules")
                self.assertTrue(explanation)

    @patch("urllib.request.build_opener")
    def test_remote_alias_never_receives_a_prompt(self, build_opener):
        transport = build_opener.return_value.open
        transport.return_value = io.BytesIO(b'{"models":[{"name":"local-test","remote_host":"https://example.org"}]}')
        self.assertEqual(analyze_url(0, "safe", [], enabled=True, model="local-test")[1], "rules")
        transport.assert_called_once()
        self.assertEqual(transport.call_args.args[0].get_method(), "GET")
