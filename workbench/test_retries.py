"""Regression tests for proofs, evaluated histories and adversary scoring."""

import json
import unittest
from unittest.mock import patch

import retries
from agent import invoke


def request(key, side, cents):
    return {"id": key, "side": side, "cents": cents}


class ReplayTests(unittest.TestCase):
    def test_delayed_decline_conflicting_payload_and_batch(self):
        denied = request(1, 1, 5000)
        paid = request(2, 0, 2525)
        batch = [denied, paid, paid, denied, request(2, 0, 2526), request(2, 1, 2525)]
        result = retries.audit(batch * 2)
        after = (9525, 5525)
        self.assertEqual(result["rows"][:6], [(12050, 3000, 0), (*after, 1), (*after, 1),
                                             (*after, 0), (*after, 2), (*after, 2)])
        self.assertEqual(result["rows"][6:], [(*after, c) for c in (0, 1, 1, 0, 2, 2)])
        self.assertEqual([m["index"] for m in result["controls"]], [2, 3, 4])

    def test_order_of_new_requests_matters(self):
        paid = request(2, 0, 2525)
        other = request(1, 1, 5000)
        a = retries.audit([paid, other, other])["rows"]
        b = retries.audit([other, paid, other])["rows"]
        self.assertEqual(a[-1], (14525, 525, 1))
        self.assertEqual(b[-1], (9525, 5525, 0))

    def test_zero_and_full_balance(self):
        full = request(999999, 0, 12050)
        zero = request(2, 0, 0)
        result = retries.audit([full, full, zero, request(3, 1, 15050), full])
        self.assertEqual(result["rows"], [(0, 15050, 1)] * 3 + [(15050, 0, 1)] * 2)

    def test_missing_deduplication_breaks_proof(self):
        broken = retries.SOURCE.replace("decide s q (s.2 q.0)", "first s q")
        self.assertNotEqual(broken, retries.SOURCE)
        process = invoke(broken, "report", project=retries.RETRY_PROJECT)
        self.assertEqual(process.returncode, 1)
        failed = [d["name"] for d in json.loads(process.stdout)["declarations"] if d["errors"]]
        self.assertIn("retry_same", failed)

    def test_no_unvalidated_input_to_checker(self):
        for bad in ([], [request(0, 1, 1)], [request(1, 2, 1)], [request(1, 0, -1)],
                    [request(True, 1, 1)], [request(1, "true", "3")], [request(1, 1, 1)] * 17,
                    [dict(request(1, 0, 1), source="unused")], [request(1, 1, 10**8)]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                retries.audit(bad)

    def test_stress(self):
        run = retries.stress()
        self.assertEqual(run["requests"], 12500)
        self.assertEqual(sum(run["final"]), sum(retries.OPENING))
        self.assertGreater(run["conflicts"], 0)

    @patch("retries.simulate", return_value=iter([]))
    def test_fail_closed_on_disagreement(self, _):
        with self.assertRaisesRegex(RuntimeError, "disagree"):
            retries.audit([request(1, 0, 1)])


def proposal(requests):
    return {"message": {"content": json.dumps({"requests": requests})}}


@patch("retries.models", return_value=["test"])
class AdversaryTests(unittest.TestCase):
    @patch("retries.ollama")
    def test_open_search_withholds_faults_and_checks_observations(self, model, _):
        debit = request(7, 0, 50)
        model.return_value = proposal([debit, debit])
        result = retries.adversary("test", "explore")
        self.assertEqual(result["controls"][0]["index"], 1)
        prompt = model.call_args.args[1]["messages"][0]["content"]
        for policy in retries.POLICIES.values():
            self.assertNotIn(policy, prompt)

    @patch("retries.ollama")
    def test_checker_confirms_target_after_a_miss(self, model, _):
        debit = request(1, 0, 5)
        model.side_effect = [proposal([debit, debit]), proposal([debit, request(1, 0, 6)])]
        result = retries.adversary("test", "blind")
        self.assertEqual(result["attempts"], 2)
        self.assertEqual(result["rows"][-1], (12045, 3005, 2))
        self.assertEqual(result["controls"][2]["observed"], (12045, 3005, 1))

    @patch("retries.ollama", return_value=proposal([request(1, 0, "bad")]))
    def test_invalid_proposals_do_not_count(self, model, _):
        with self.assertRaisesRegex(ValueError, "No confirmed"):
            retries.adversary("test", "forget")
        self.assertEqual(model.call_count, 3)


if __name__ == "__main__":
    unittest.main()
