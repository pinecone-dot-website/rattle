import io
import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import traffic


class TrafficTests(unittest.TestCase):
    def test_backward_blocks(self):
        with patch.object(traffic, "BLOCK", 5):
            rows = list(traffic.backwards(io.BytesIO(b"first\nlonger than block\nlast")))
        self.assertEqual(rows, [b"last", b"longer than block", b"first"])

    def test_private_summary(self):
        def line(time, status, agent="browser"):
            return f'visitor - - [{time} +0000] "GET /private HTTP/1.1" {status} 5 "-" "{agent}"\n'

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "example.access.log").write_text(
                line("06/Dec/2026:06:59:59", 500)
                + line("06/Dec/2026:07:00:00", 502)
                + line("20/Dec/2026:06:59:59", 200)
                + line("20/Dec/2026:16:13:26", 503)
                + line("20/Dec/2026:16:13:27", 200)
                + line("20/Dec/2026:16:15:00", 200, "Fable-origin-trial/2")
                + line("20/Dec/2026:16:28:26", 504)
                + line("20/Dec/2026:16:28:27", 503)
            )
            result = traffic.aggregate(root, datetime(2026, 12, 20, 16, 28, 27, tzinfo=UTC))
        self.assertEqual(result["requests"], {"example.access.log": 2})
        self.assertEqual(result["http_5xx"], {"example.access.log": 1})
        self.assertEqual(result["hours"], {"2026-12-06 00": [1, 1], "2026-12-19 23": [1, 0]})
        self.assertEqual(result["historical_15m"]["intervals"], 1344)
        self.assertEqual(next(traffic.hourly(result)), (0, 0, 1, 1))
        for string in ("visitor", "private", "browser"):
            self.assertNotIn(string, json.dumps(result))
