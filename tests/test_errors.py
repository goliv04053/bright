import json
import socket
import unittest
import urllib.error

from chance import errors, net
from langs import InLanguage


class ErrorTextTests(InLanguage, unittest.TestCase):
    def test_http(self):
        self.assertIn("fora do ar", errors.describe(net.HTTPError(503, "https://x/")))
        self.assertIn("apagado", errors.describe(net.HTTPError(404, "https://x/")))

    def test_offline(self):
        e = urllib.error.URLError(socket.gaierror(-3, "Temporary failure in name resolution"))
        self.assertTrue(errors.is_offline(e))
        self.assertEqual(errors.describe(e), "Sem conexão com a internet")

    def test_timeout(self):
        e = urllib.error.URLError(socket.timeout("timed out"))
        self.assertFalse(errors.is_offline(e))
        self.assertIn("demorou", errors.describe(e))

    def test_parse(self):
        try:
            json.loads("<html>")
        except json.JSONDecodeError as e:
            self.assertIn("não entende", errors.describe(e))

    def test_detail_keeps_technical_text(self):
        self.assertIn("503", errors.detail(net.HTTPError(503, "https://x/")))


if __name__ == "__main__":
    unittest.main()
