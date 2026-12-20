"""Check the English factory with deterministic agent replies and real AnTT."""

import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from agent import CHECKER
import factory as f
from server import archive

GOOD = dict(stocked="leb 1 stock", funded="leb price credit", success=f.SOLD,
            jam=f.REFUND, short=f.KEEP, empty=f.REFUND, proof="grind")
TEXT = f.compile_candidate(f.DEMO, GOOD)


class VendingTests(unittest.TestCase):
    def test_approved_machine_and_sequence(self):
        self.assertTrue(f.verify(TEXT)["verified"])
        events = ["coin 0", "buy 0", "coin 1", "buy 0", "coin 1", "jam 1", "coin 0", "cancel"]
        self.assertEqual(f.evaluate(f.DEMO, TEXT, events), dict(
            inserted=250, credit=0, earned=75, returned=175, sold=1, stocks=[1, 1]))

    def test_exhaustion_and_exact_change(self):
        history = ["coin 1", "coin 0", "buy 1"]
        state = f.evaluate(f.DEMO, TEXT, history)
        self.assertEqual((state["returned"], state["sold"], state["stocks"]), (0, 1, [2, 0]))
        state = f.evaluate(f.DEMO, TEXT, history + ["coin 1", "buy 1"])
        self.assertEqual((state["returned"], state["earned"], state["credit"]), (100, 125, 0))

    def test_reversed_policies_change_both_proof_and_behavior(self):
        spec = dict(f.DEMO, short="refund", empty="hold")
        broken = f.verify(f.compile_candidate(spec, GOOD))
        self.assertIn("short", broken["failures"])
        self.assertIn("empty", broken["failures"])
        text = f.compile_candidate(spec, dict(GOOD, short=f.REFUND, empty=f.KEEP))
        self.assertTrue(f.verify(text)["verified"])
        state = f.evaluate(spec, text, ["coin 0", "buy 0", "coin 1", "coin 1", "buy 1", "coin 0", "buy 1"])
        self.assertEqual((state["credit"], state["earned"], state["returned"]), (25, 125, 100))

    def test_label_cannot_inject_source(self):
        spec = dict(f.DEMO, products=[dict(name="x -- ?goal", price=25, stock=0)])
        self.assertNotIn("?goal", f.compile_candidate(spec, GOOD))
        for key, value in [("coins", [True]), ("coins", [25,25]), ("short","skip"),
                           ("products", []), ("products", [dict(name="X",price="1",stock=0)])]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                f.source(dict(f.DEMO, **{key:value}))
        with self.assertRaises(ValueError):
            f.compile_candidate(f.DEMO, dict(GOOD, proof="grind\naxiom bad : ⊥"))

    def test_reject_malformed_and_out_of_range_actions(self):
        for history in [["coin 2"],["buy 5"],["jam -1"],["cancel\nentry"],[True],["coin 1"]*51]:
            with self.subTest(history=history), self.assertRaises(ValueError):
                f.evaluate(f.DEMO, TEXT, history)

    def test_faults_are_refused(self):
        for fault, expected in [("jam", "jammed"), ("stock", "sale_stock"), ("change", "sale_cash")]:
            token = f.save(dict(source=TEXT, spec=f.DEMO, choices=GOOD))
            result = f.api("break",dict(token=token, fault=fault))
            self.assertFalse(result["verified"])
            self.assertIn(expected, result["failures"])


@patch("factory.models", return_value=["local"])
class WorkflowTests(unittest.TestCase):
    data = dict(model="local", request="Sell tea and water.", spec=f.DEMO)

    @patch("factory.ask")
    def test_no_build_before_review_and_approval(self, ask, _):
        ask.return_value = dict(concern="Check the amount", actions=["coin 0","buy 1"])
        review = f.api("review",self.data)
        self.assertIn("?implementation", review["source"])
        for case in [dict(approved=False), dict(approved=1),
                     dict(approved=True, spec=dict(f.DEMO, empty="hold"))]:
            with self.assertRaises(ValueError):
                f.api("build", dict(self.data, token=review["token"], **case))
        for op in ["play","export"]:
            with self.assertRaises(ValueError):
                f.api(op, dict(token=review["token"]))
        self.assertEqual(ask.call_count, 1)

    @patch("factory.ollama")
    def test_repair_export_and_recheck(self, ollama, _):
        def reply(data):
            return {"message":{"content":json.dumps(data)}}
        ollama.side_effect = [reply(dict(f.DEMO, scope="vending")),
                              reply(dict(concern="Test a jam", actions=["coin 0","jam 1"])),
                              reply(dict(GOOD, short=f.REFUND)), reply(GOOD)]
        draft = f.api("draft",self.data)
        review = f.api("review",dict(self.data, spec=draft["spec"]))
        built = f.api("build",dict(token=review["token"], approved=True, spec=draft["spec"]))
        self.assertEqual([a["verified"] for a in built["attempts"]], [False, True])
        self.assertIn("Change short", ollama.call_args.args[1]["messages"][1]["content"])
        state = f.api("play",dict(token=built["token"], events=review["critique"]["actions"]))
        self.assertEqual(state["returned"], 25)
        result = f.api("export", dict(token=built["token"]))
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(io.BytesIO(archive(result))) as package:
                self.assertEqual(json.loads(package.read("spec.json")),draft["spec"])
                package.extractall(tmp)
            subprocess.run([CHECKER,"check","--no-cache",Path(tmp,"Lib.antt")],capture_output=True,check=True)

    @patch("factory.ask")
    def test_invalid_model_output_never_builds(self, ask, _):
        ask.return_value = dict(GOOD, proof="bogus")
        text, attempts = f.engineer("local", f.DEMO)
        self.assertIsNone(text)
        self.assertEqual(len(attempts), 3)
        ask.return_value = dict(f.DEMO, scope="unrelated")
        with self.assertRaises(ValueError):
            f.api("draft",self.data)
