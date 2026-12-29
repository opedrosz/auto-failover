"""Tests for AEGIS evidence review and the decision-state demonstrator."""

import io
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock
import threading
import unittest
from dataclasses import replace

from review_lab import DecisionReviewer, Evidence, examples, main, render, review


class ReviewLabTests(unittest.TestCase):
    def setUp(self):
        self.evidence = Evidence("sample", 1, "failed", True, 0, True)

    def decide(self, ev, reviewer=None, **kwargs):
        args = dict(
            request="sample", generation=1, repeat_safe=True,
            error={"status": 503},
            alternatives=[{"alias": "beta", "allowed": True}],
        )
        args.update(kwargs)
        return (reviewer or DecisionReviewer()).review(ev, **args)

    def test_confirmed_proposes_without_dispatch(self):
        result = self.decide(self.evidence)
        self.assertEqual(result["decision"], "proposal")
        self.assertEqual(result["state"], "confirmed")
        self.assertEqual(result["alternative"], "beta")
        self.assertEqual(result["exit_code"], 0)

    def test_no_or_wrong_evidence_is_uncertain(self):
        for ev in (
            None, "evidence", {},
            replace(self.evidence, generation=2),
            replace(self.evidence, request="other"),
            replace(self.evidence, request=""),
        ):
            with self.subTest(evidence=ev):
                result = self.decide(ev)
                self.assertEqual(result["state"], "uncertain")
                self.assertEqual(result["decision"], "blocked")
                self.assertEqual(result["exit_code"], 2)

    def test_terminal_alone_is_not_closure(self):
        for ev in (
            replace(self.evidence, transport_closed=False),
            replace(self.evidence, runtime_stopped=False),
            replace(self.evidence, terminal="unknown"),
            replace(self.evidence, terminal=""),
            replace(self.evidence, operations_in_flight=1),
            replace(self.evidence, operations_in_flight=-1),
        ):
            with self.subTest(evidence=ev):
                self.assertEqual(self.decide(ev)["reason"],
                                 "closure_not_confirmed")

    def test_strict_evidence_types(self):
        for ev in (
            replace(self.evidence, runtime_stopped=1),
            replace(self.evidence, transport_closed=1),
            replace(self.evidence, operations_in_flight=False),
            replace(self.evidence, generation=True),
            replace(self.evidence, generation=1.0),
        ):
            with self.subTest(evidence=ev):
                self.assertEqual(self.decide(ev)["state"], "uncertain")

    def test_invalid_request_generation_attempt(self):
        for kwargs in (
            {"request": ""}, {"request": None}, {"generation": 0},
            {"generation": True}, {"generation": "1"}, {"attempt": -1},
            {"attempt": 1.5},
        ):
            with self.subTest(kwargs=kwargs):
                result = self.decide(self.evidence, **kwargs)
                self.assertEqual(result["state"], "uncertain")
                self.assertEqual(result["exit_code"], 2)

    def test_refusal_and_billing_beat_transient(self):
        for error in (
            {"status": 503, "message": "policy refusal"},
            {"status": 503, "message": "billing required"},
            {"status": 402},
        ):
            with self.subTest(error=error):
                result = self.decide(self.evidence, error=error)
                self.assertEqual(result["state"], "confirmed")
                self.assertEqual(result["decision"], "blocked")

    def test_repeat_safe_and_allowed_must_be_exactly_true(self):
        self.assertEqual(
            self.decide(self.evidence, repeat_safe="true")["exit_code"], 2)
        self.assertEqual(
            self.decide(
                self.evidence,
                alternatives=[{"alias": "beta", "allowed": 1}],
            )["exit_code"], 2)

    def test_quota_needs_cost_authorization_in_lab_too(self):
        error = {"message": "quota exceeded"}
        blocked = self.decide(self.evidence, error=error)
        self.assertEqual(blocked["decision"], "blocked")
        self.assertEqual(blocked["reason"], "autorizacao_de_custo_necessaria")
        approved = self.decide(
            self.evidence, error=error, cost_authorized=True)
        self.assertEqual(approved["decision"], "proposal")

    def test_replay_of_same_request_generation_is_blocked(self):
        reviewer = DecisionReviewer()
        first = self.decide(self.evidence, reviewer=reviewer)
        second = self.decide(self.evidence, reviewer=reviewer)
        self.assertEqual(first["decision"], "proposal")
        self.assertEqual(second["decision"], "blocked")
        self.assertEqual(second["reason"], "replay")
        self.assertEqual(second["state"], "uncertain")

    def test_blocked_review_also_consumes_generation(self):
        reviewer = DecisionReviewer()
        first = self.decide(
            replace(self.evidence, runtime_stopped=False), reviewer=reviewer)
        second = self.decide(self.evidence, reviewer=reviewer)
        self.assertEqual(first["reason"], "closure_not_confirmed")
        self.assertEqual(second["reason"], "replay")

    def test_stale_generation_is_blocked_newer_is_accepted(self):
        reviewer = DecisionReviewer()
        newer = Evidence("sample", 2, "failed", True, 0, True)
        self.assertEqual(
            self.decide(newer, reviewer=reviewer, generation=2)["decision"],
            "proposal")
        stale = self.decide(self.evidence, reviewer=reviewer, generation=1)
        self.assertEqual(stale["reason"], "stale_generation")
        newest = Evidence("sample", 3, "failed", True, 0, True)
        self.assertEqual(
            self.decide(newest, reviewer=reviewer, generation=3)["decision"],
            "proposal")

    def test_different_requests_have_independent_custody(self):
        reviewer = DecisionReviewer()
        self.assertEqual(
            self.decide(self.evidence, reviewer=reviewer)["decision"],
            "proposal")
        other = Evidence("other", 1, "failed", True, 0, True)
        self.assertEqual(
            self.decide(other, reviewer=reviewer, request="other")["decision"],
            "proposal")

    def test_concurrent_replay_admits_exactly_one_review(self):
        reviewer = DecisionReviewer()
        results = []
        threads = [
            threading.Thread(
                target=lambda: results.append(
                    self.decide(self.evidence, reviewer=reviewer)["decision"]))
            for _ in range(16)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        self.assertEqual(results.count("proposal"), 1)
        self.assertEqual(results.count("blocked"), 15)

    def test_stateless_review_has_no_replay_memory(self):
        kwargs = dict(
            request="sample", generation=1, repeat_safe=True,
            error={"status": 503},
            alternatives=[{"alias": "beta", "allowed": True}],
        )
        self.assertEqual(review(self.evidence, **kwargs)["decision"], "proposal")
        # Documented limitation: the stateless form cannot detect replay.
        self.assertEqual(review(self.evidence, **kwargs)["decision"], "proposal")

    def test_static_report_escapes_untrusted_data(self):
        output = render([{"case": "<script>alert(1)</script>",
                          "reason": '"><img src=x>'}])
        self.assertNotIn("<script>", output)
        self.assertNotIn("<img", output)
        self.assertIn("&lt;script&gt;", output)
        self.assertIn("default-src 'none'", output)
        self.assertIn("Desktop Decision-State Demonstrator", output)

    def test_main_batch_case_and_html(self):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["review_lab.py"]), redirect_stdout(out):
            self.assertEqual(main(), 0)
        self.assertIn('"case": "transient"', out.getvalue())
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["review_lab.py", "--case", "refusal"]), redirect_stdout(out):
            self.assertEqual(main(), 2)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "report.html"
            with mock.patch.object(sys, "argv", ["review_lab.py", "--html", str(target)]), redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
            self.assertIn("Decision-State Demonstrator", target.read_text())
            with mock.patch.object(sys, "argv", ["review_lab.py", "--html", str(target)]), redirect_stdout(io.StringIO()):
                with self.assertRaises(FileExistsError):
                    main()

    def test_matrix_and_single_case_exit_codes(self):
        rows = examples()
        self.assertEqual([r["exit_code"] for r in rows], [0, 2, 2, 2, 2, 2, 2])
        for case, expected in (("transient", 0), ("cancel in flight", 2)):
            proc = subprocess.run(
                [sys.executable, "-B", "review_lab.py", "--case", case],
                capture_output=True, text=True, timeout=10)
            self.assertEqual(proc.returncode, expected, proc.stderr)


if __name__ == "__main__":
    unittest.main()
