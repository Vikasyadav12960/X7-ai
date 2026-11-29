import unittest

from checker import InvalidURL, check_url, scan_url


class URLCheckerTests(unittest.TestCase):
    def test_neutral_reserved_domain(self):
        score, verdict, reasons = check_url("https://example.com/")

        self.assertEqual((score, verdict), (0, "safe"))
        self.assertTrue(reasons)

    def test_ip_address_is_flagged(self):
        score, verdict, _ = check_url("https://192.0.2.1/")

        self.assertGreaterEqual(score, 30)
        self.assertEqual(verdict, "suspicious")

    def test_combined_indicators_cap_score_at_100(self):
        score, verdict, _ = check_url(
            "http://local-user@192.0.2.1/login/verify/prize/"
            + "a" * 80
        )

        self.assertEqual((score, verdict), (100, "dangerous"))

    def test_idn_and_ipv6_are_represented_as_origins(self):
        cases = {
            "HTTPS://bücher.example./catalog": "https://xn--bcher-kva.example",
            "https://[2001:db8::1]:8443/system": "https://[2001:db8::1]:8443",
        }

        for url, origin in cases.items():
            with self.subTest(url=url):
                self.assertEqual(scan_url(url).url, origin)

    def test_invalid_url_is_rejected_without_result(self):
        for value in ("", "file:///tmp/demo", "https://[::1", "https://example.com:99999"):
            with self.subTest(value=value), self.assertRaises(InvalidURL):
                check_url(value)
