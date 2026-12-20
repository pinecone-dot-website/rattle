"""Run against the real native checker, without a running Ollama service."""

import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from agent import check, CHECKER, models, propose, run, TASKS, transact
from server import archive
import verification
import worker


class ExampleTests(unittest.TestCase):
    def submit(self, rule, proof="omega", key="capacity"):
        job = dict(op="check", task=key, implementation=rule, proof=proof)
        result = verification.verify(job)
        return worker.response(json.dumps(result).encode(), job)

    def test_custom_examples(self):
        self.assertEqual(self.submit("capacity + 1")["counterexample"],
                         dict(inputs=[8, 3], actual=9, expected=5))
        self.assertEqual(self.submit("5")["counterexample"], dict(inputs=[8, 0], actual=5, expected=8))
        proof = TASKS["ledger"].example[1]
        self.assertEqual(self.submit("(sender, receiver, false)", proof, "ledger")["counterexample"],
                         dict(inputs=[5525, 9525, 5525], actual=[5525, 9525, False], expected=[0, 15050, True]))
        wrong = TASKS["ledger"].example[0].replace("receiver + amount", "receiver")
        self.assertEqual(self.submit(wrong, proof, "ledger")["counterexample"]["actual"], [0, 9525, True])

    def test_passing_samples_are_not_a_proof(self):
        for key, rule in [("capacity", "capacity - used"), ("ledger", TASKS["ledger"].example[0]),
                          ("capacity", "min 100 (capacity - used)")]:
            result = self.submit(rule, "refl", key)
            self.assertEqual(result["status"], "rejected")
            self.assertEqual(result["samples_passed"], len(verification.SAMPLES[key]))
            self.assertNotIn("counterexample", result)

    def test_only_sample_checked_definitions_after_rejection(self):
        with patch.object(verification, "sample_rule") as sample:
            self.assertEqual(self.submit("capacity - used")["status"], "verified")
            self.assertEqual(self.submit("capacity + used", "?goal")["status"], "open")
            self.assertEqual(self.submit("capacity +")["status"], "rejected")
            sample.assert_not_called()

    def test_failed_sample_is_still_a_rejection(self):
        report = check(TASKS["capacity"], "capacity + 1", "omega")
        with patch("agent.check", return_value=report):
            for output in (verification.agent.CheckerTimeout(), subprocess.CompletedProcess([], 1, ""),
                           subprocess.CompletedProcess([], 0, "(9, 9)"),
                           subprocess.CompletedProcess([], 0, "(9, 9, 9, 9, 9, 9, 9, 9, 9, false)")):
                with patch("agent.invoke", side_effect=[output]) as invoke:
                    result = self.submit("capacity + 1")
                    self.assertEqual(set(result), {"status", "message"})
                    self.assertEqual(result["status"], "rejected")
                    self.assertNotIn("correct :", invoke.call_args.args[0])
                    self.assertEqual(invoke.call_args.kwargs["timeout"], 3)
        with patch("agent.check", return_value=dict(report, ms=12000)), patch("agent.invoke") as invoke:
            self.assertEqual(self.submit("capacity + 1")["status"], "rejected")
            invoke.assert_not_called()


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


class LedgerTests(unittest.TestCase):
    task = TASKS["ledger"]

    def test_reference_and_export(self):
        result = check(self.task, *self.task.example)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["checked"], ["deposit", "deposit_correct", "withdraw",
                                             "withdraw_correct", "transfer", "correct"])
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(io.BytesIO(archive(result))) as package:
                package.extractall(tmp)
            subprocess.run([CHECKER, "check", "--no-cache", Path(tmp, "Lib.antt")],
                           check=True, capture_output=True)

    def test_contract_excludes_wrong_transfers(self):
        good, proof = self.task.example
        for candidate in (
            self.task.starter,
            good.replace("receiver + amount", "receiver + amount + 1"),
            good.replace("receiver + amount", "receiver"),
            good.replace("sender, receiver, false", "0, receiver, false"),
            good.replace("false", "true"),
            "(sender, receiver, false)",  # conserves money but always declines
        ):
            with self.subTest(candidate=candidate):
                result = check(self.task, candidate, proof)
                self.assertEqual(result["status"], "rejected")
                self.assertIn("transfer", result["checked"])
                self.assertNotIn("correct", result["checked"])

    def test_evaluate_transactions(self):
        for op, amount, first, second, ok in (
            ("deposit", "0", "25", "10", True),
            ("deposit", "9007199254740993", "9007199254741018", "10", True),
            ("withdraw", "25", "0", "10", True),
            ("withdraw", "26", "25", "10", False),
            ("transfer", "0", "25", "10", True),
            ("transfer", "24", "1", "34", True),
            ("transfer", "25", "0", "35", True),
            ("transfer", "26", "25", "10", False),
        ):
            with self.subTest(op=op, amount=amount):
                self.assertEqual(transact(*self.task.example, op, "25", "10", amount),
                                 dict(balance=first, other=second, accepted=ok))

    def test_refuse_unverified_or_invalid_entries(self):
        with self.assertRaises(ValueError):
            transact(self.task.starter, "?goal", "transfer", "0", "0", "1")
        for value in ("-1", "1.5", "0\nentry = 0", 1, None, "9" * 31):
            with self.subTest(value=value), self.assertRaises(ValueError):
                transact(*self.task.example, "deposit", "0", "0", value)

    @patch("agent.ollama")
    def test_agent_branches_are_checked(self, request):
        request.return_value = {"message": {"content": json.dumps({
            "test": "leb amount sender", "approved": "(sender - amount, receiver + amount, true)",
            "declined": "(sender, receiver, false)", "proof": "(grind, grind, grind)",
        })}}
        events = list(run(self.task, self.task.starter, "?goal", "test", 1))
        self.assertEqual(events[-1]["result"]["status"], "verified")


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
