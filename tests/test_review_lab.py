import subprocess
import sys
import unittest
from dataclasses import replace

from review_lab import Evidence, examples, render, review


class ReviewLabTests(unittest.TestCase):
    def setUp(self):
        self.evidence = Evidence("sample", 1, "failed", True, 0, True)

    def decide(self, ev, **kwargs):
        args = dict(request="sample", generation=1, repeat_safe=True, error={"status": 503},
                    alternatives=[{"alias": "beta", "allowed": True}])
        return review(ev, **(args | kwargs))

    def test_confirmed_proposes_without_dispatch(self):
        self.assertEqual(self.decide(self.evidence)["decision"], "proposal")

    def test_no_evidence(self):
        self.assertEqual(self.decide(None)["state"], "uncertain")

    def test_old_generation_or_request(self):
        for e in (replace(self.evidence, generation=2), replace(self.evidence, request="other")):
            self.assertEqual(self.decide(e)["state"], "uncertain")

    def test_terminal_candidate_not_closure(self):
        for e in (replace(self.evidence, transport_closed=False), replace(self.evidence, runtime_stopped=False),
                  replace(self.evidence, terminal="unknown"), replace(self.evidence, operations_in_flight=1)):
            self.assertEqual(self.decide(e)["exit_code"], 2)

    def test_strict_evidence_types(self):
        for e in (replace(self.evidence, runtime_stopped=1), replace(self.evidence, operations_in_flight=False),
                  replace(self.evidence, generation=True)):
            self.assertEqual(self.decide(e)["state"], "uncertain")

    def test_refusal_over_transient(self):
        self.assertEqual(self.decide(self.evidence, error={"status": 503, "message": "policy refusal"})["decision"], "blocked")

    def test_authorization_and_repeat_safe(self):
        self.assertEqual(self.decide(self.evidence, repeat_safe="true")["exit_code"], 2)
        self.assertEqual(self.decide(self.evidence, alternatives=[{"alias": "beta", "allowed": 1}])["exit_code"], 2)

    def test_static_report_escapes_untrusted_data(self):
        output = render([{"case": "<script>alert(1)</script>"}])
        self.assertNotIn("<script>", output)
        self.assertIn("&lt;script&gt;", output)
        self.assertIn("default-src 'none'", output)

    def test_matrix_and_single_case_exit_code(self):
        self.assertEqual([r["exit_code"] for r in examples()], [0, 2, 2, 2, 2, 2, 2])
        for case, expected in (("transient", 0), ("cancel in flight", 2)):
            proc = subprocess.run([sys.executable, "-B", "review_lab.py", "--case", case],
                                  capture_output=True, text=True, timeout=5)
            self.assertEqual(proc.returncode, expected)
