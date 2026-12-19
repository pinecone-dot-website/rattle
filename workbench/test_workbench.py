"""Run against the real native checker, without a running Ollama service."""

import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from agent import check, CHECKER, models, propose, run, TASKS
from server import archive


class CheckerTests(unittest.TestCase):
    def test_contracts_reject_broken_starters_and_accept_solutions(self):
        for key, implementation, proof in (
            ("capacity", "capacity - used", "omega"),
            ("clamp", "min x 255", "(omega, omega, omega)"),
            ("packets", "(n + 7) / 8", "(omega, omega)"),
        ):
            with self.subTest(key=key):
                task = TASKS[key]
                sketch = check(task, task.starter, "?goal")
                self.assertEqual(sketch["status"], "open")
                self.assertTrue(sketch["goals"][0]["target"])
                broken = check(task, task.starter, proof)
                self.assertEqual(broken["status"], "rejected")
                self.assertTrue(broken["errors"])
                valid = check(task, implementation, proof)
                self.assertEqual(valid["status"], "verified")
                self.assertEqual(valid["checked"], [task.name, "correct"])
                self.assertIn(task.contract, valid["source"])

    def test_syntax_error_is_not_a_pass(self):
        bad = check(TASKS["capacity"], "capacity - used", "(")
        self.assertEqual(bad["status"], "rejected")
        self.assertNotIn("rattle-check-", bad["errors"][0])

    def test_cannot_inject_declarations_or_disable_contract(self):
        for expr in ("0\naxiom cheat : ⊥", "0 --", "0 {-", "0\rcorrect", "0\u2028proof", "0;", "0" * 257):
            for args in [(expr, "omega"), ("0", expr)]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    check(TASKS["capacity"], *args)

    def test_download_checks_again_as_a_project(self):
        result = check(TASKS["capacity"], "capacity - used", "omega")
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(io.BytesIO(archive(result))) as package:
                self.assertEqual(set(package.namelist()), {"Lib.antt", "antt-project.json"})
                package.extractall(tmp)
            self.assertEqual(Path(tmp, "Lib.antt").read_text(), result["source"])
            subprocess.run([CHECKER, "check", "--no-cache", tmp], check=True, capture_output=True)


class AgentTests(unittest.TestCase):
    def test_feedback_repairs_bad_code_and_stops(self):
        calls = []
        def generate(model, task, source, feedback):
            calls.append((source, feedback))
            if len(calls) == 1:
                return "0", "omega"
            return "capacity - used", "omega"
        events = list(run(TASKS["capacity"], "capacity + used", "?goal", "test", 5, generate))
        checks = [event["result"] for event in events if event["type"] == "check"]
        self.assertEqual([c["status"] for c in checks], ["rejected", "verified"])
        self.assertEqual(len(calls), 2)
        self.assertIn(checks[0]["errors"][0][:30], calls[1][1])
        self.assertEqual(checks[0]["source"], calls[1][0])

    def test_invalid_replies_cannot_escape_attempt_limit(self):
        events = list(run(TASKS["clamp"], "x", "?goal", "test", 2,
                          lambda *_: ("0\ncorrect = ?", "omega")))
        self.assertEqual([e["type"] for e in events], ["progress", "invalid"] * 2)
        for limit in (0, 6, True):
            with self.assertRaises(ValueError):
                list(run(TASKS["clamp"], "x", "?goal", "test", limit))

    def test_verified_input_does_not_call_model(self):
        events = list(run(TASKS["capacity"], "capacity - used", "omega", "test", 2,
                          lambda *_: self.fail("Already solved")))
        self.assertEqual(events[0]["attempt"], 0)

    @patch("agent.ollama")
    def test_ollama_echo_and_bad_json(self, request):
        request.return_value = {"message": {"content": json.dumps({
            "implementation": "remaining capacity used = capacity - used",
            "proof": "correct capacity used = omega",
        })}}
        self.assertEqual(propose("test", TASKS["capacity"], "", ""), ("capacity - used", "omega"))
        request.return_value = {"message": {"content": "not JSON"}}
        with self.assertRaises(ValueError):
            propose("test", TASKS["capacity"], "", "")

    @patch("agent.ollama")
    def test_no_cloud_tags_or_remote_aliases(self, request):
        request.return_value = {"models": [
            {"name": "local", "size": 100},
            {"name": "x:cloud", "size": 100},
            {"name": "alias", "size": 100, "remote_model": "x"},
            {"name": "alias2", "size": 100, "remote_host": "remote"},
        ]}
        self.assertEqual(models(), ["local"])


if __name__ == "__main__":
    unittest.main()
