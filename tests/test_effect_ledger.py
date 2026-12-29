
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from threading import Barrier

from failover_manager import CostScope, FailoverManager
from failover_manager.effect_ledger import EffectLedger

INTENT = "1" * 64
EVIDENCE = "2" * 64


def paid_scope(alias):
    return CostScope(alias, f"provider-{alias}", "configuration-1", "quote-1", "USD", 100)


class EffectLedgerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.ledger = EffectLedger(self.path)

    def test_concurrent_reservation_is_unique(self):
        def reserve(_):
            return EffectLedger(self.path).reserve("job", INTENT)

        with ThreadPoolExecutor(max_workers=8) as workers:
            self.assertEqual(sum(workers.map(reserve, range(24))), 1)
        self.assertEqual(self.ledger.lookup("job").state, "uncertain")

    def test_restart_and_lost_commit_response(self):
        self.assertTrue(self.ledger.reserve("job", INTENT))
        reopened = EffectLedger(self.path)
        self.assertFalse(reopened.reserve("job", INTENT))
        record = reopened.reconcile("job", INTENT, state="committed", evidence_sha256=EVIDENCE, verified=True)
        self.assertEqual(record, self.ledger.reconcile(
            "job", INTENT, state="committed", evidence_sha256=EVIDENCE, verified=True))
        self.assertFalse(self.ledger.reserve("job", INTENT))
        with self.assertRaises(ValueError):
            self.ledger.reconcile("job", INTENT, state="no_effect", evidence_sha256=EVIDENCE, verified=True)

    def test_verification_and_binding_are_mandatory(self):
        self.ledger.reserve("job", INTENT)
        with self.assertRaises(ValueError):
            self.ledger.reserve("job", EVIDENCE)
        for verified in (False, 1, "true"):
            with self.assertRaises(ValueError):
                self.ledger.reconcile("job", INTENT, state="committed", evidence_sha256=EVIDENCE, verified=verified)
        self.assertEqual(self.ledger.lookup("job").state, "uncertain")
        self.ledger.reconcile("job", INTENT, state="no_effect", evidence_sha256=EVIDENCE, verified=True)
        self.assertFalse(self.ledger.reserve("job", INTENT))

    def test_unrelated_database_refused(self):
        other = self.path.with_name("other.db")
        db = sqlite3.connect(other)
        try:
            db.execute("CREATE TABLE unrelated (id INTEGER)")
        finally:
            db.close()
        with self.assertRaises(ValueError):
            EffectLedger(other)

    def test_concurrent_terminal_reconciliation_chooses_one_outcome(self):
        self.ledger.reserve("job", INTENT)
        start = Barrier(4)

        def reconcile(index):
            ledger = EffectLedger(self.path)
            state = ("committed", "no_effect")[index % 2]
            start.wait(timeout=10)
            try:
                return ledger.reconcile(
                    "job", INTENT, state=state, evidence_sha256=EVIDENCE, verified=True
                )
            except ValueError as error:
                self.assertEqual(str(error), "terminal outcome already recorded")
                return None

        with ThreadPoolExecutor(max_workers=4) as workers:
            results = list(workers.map(reconcile, range(4)))
        winner = self.ledger.lookup("job")
        self.assertEqual(sum(result == winner for result in results), 2)
        self.assertEqual(results.count(None), 2)
        self.assertFalse(self.ledger.reserve("job", INTENT))

    def test_process_exit_before_and_after_receipt_commit(self):
        snippet = """
import os
import sys
from failover_manager.effect_ledger import EffectLedger
ledger = EffectLedger(sys.argv[1])
if sys.argv[2] == "reserve":
    assert ledger.reserve("job", "1" * 64)
else:
    ledger.reconcile("job", "1" * 64, state="committed", evidence_sha256="2" * 64, verified=True)
os._exit(19)
"""
        for phase, state in (("reserve", "uncertain"), ("commit", "committed")):
            process = subprocess.run(
                [sys.executable, "-B", "-c", snippet, str(self.path), phase], timeout=20
            )
            self.assertEqual(process.returncode, 19)
            reopened = EffectLedger(self.path)
            self.assertEqual(reopened.lookup("job").state, state)
            self.assertFalse(reopened.reserve("job", INTENT))
        self.assertEqual(reopened.lookup("job").evidence_sha256, EVIDENCE)

    def test_missing_backing_file_is_not_recreated_by_live_handle(self):
        self.ledger.reserve("job", INTENT)
        self.path.rename(self.path.with_suffix(".saved"))
        with self.assertRaises(sqlite3.OperationalError):
            self.ledger.reserve("job", INTENT)
        self.assertFalse(self.path.exists())

    def test_invalid_stored_digest_is_refused_on_lookup_and_reconcile(self):
        self.ledger.reserve("job", INTENT)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE operations SET intent_sha256=''")
        for operation in (
            lambda: self.ledger.lookup("job"),
            lambda: self.ledger.reserve("job", INTENT),
            lambda: self.ledger.reconcile(
                "job", INTENT, state="committed", evidence_sha256=EVIDENCE, verified=True
            ),
        ):
            with self.assertRaisesRegex(ValueError, "expected a lowercase SHA-256 digest"):
                operation()

    def test_four_processes_share_one_reservation(self):
        start = Barrier(4)
        snippet = """
import sys
from failover_manager.effect_ledger import EffectLedger
sys.exit(0 if EffectLedger(sys.argv[1]).reserve("job", "1" * 64) else 24)
"""
        def contender(_):
            start.wait(timeout=10)
            return subprocess.run(
                [sys.executable, "-B", "-c", snippet, str(self.path)], timeout=20, check=False
            ).returncode

        with ThreadPoolExecutor(max_workers=4) as workers:
            self.assertEqual(sorted(workers.map(contender, range(4))), [0, 24, 24, 24])
        self.assertEqual(EffectLedger(self.path).lookup("job").state, "uncertain")

    def test_abrupt_exit_inside_terminal_transaction_rolls_back(self):
        snippet = """
import os
import sys
from failover_manager.effect_ledger import EffectLedger
ledger = EffectLedger(sys.argv[1])
with ledger._connection() as db:
    db.execute("UPDATE operations SET state=?, evidence_sha256=? WHERE operation_id=?",
               ("committed", "2" * 64, "job"))
    os._exit(23)
"""
        self.ledger.reserve("job", INTENT)
        child = subprocess.run([sys.executable, "-B", "-c", snippet, str(self.path)], timeout=20)
        self.assertEqual(child.returncode, 23)
        reopened = EffectLedger(self.path)
        self.assertEqual(reopened.lookup("job").state, "uncertain")
        self.assertFalse(reopened.reserve("job", INTENT))
        self.assertEqual(reopened.reconcile("job", INTENT, state="committed",
                                            evidence_sha256=EVIDENCE, verified=True).state, "committed")


class PolicyRefinementTests(unittest.TestCase):
    def test_uncertain_outcome_does_not_consume_probe(self):
        manager = FailoverManager(cooldown_period=0, circuit_breaker_threshold=1)
        manager.registrar_falha("fallback")
        for uncertain in (True, None, 1, 0):
            plan = manager.executar_failover("job", {"status": 503}, {}, [{"alias":"fallback", "allowed": True}],
                                            retry_safe=True, outcome_uncertain=uncertain)
            self.assertEqual(plan["motivo"], "efeito_anterior_incerto")
        self.assertEqual(manager.pode_executar("fallback"), (True, "half_open_probe"))

    def test_paid_alternative_requires_explicit_consent_even_on_transient_error(self):
        manager = FailoverManager()
        scope = paid_scope("paid")
        providers = [{"alias": "paid", "allowed": True, "requires_cost_authorization": True,
                      "cost_scope": scope},
                     {"alias": "free", "allowed": True}]
        for consent, selected in ((None, "free"), (False, "free"), (1, "free"), (True, "free")):
            plan = manager.executar_failover("job", {"status": 503}, {}, providers,
                                            retry_safe=True, cost_authorized=consent)
            self.assertEqual(plan["novo_provedor"], selected)
        plan = manager.executar_failover(
            "job", {"status": 503}, {}, providers, retry_safe=True,
            cost_authorized=True, cost_authorized_for="paid", cost_authorized_scope=scope
        )
        self.assertEqual(plan["novo_provedor"], "paid")

    def test_scoped_consent_cannot_move_to_unapproved_provider(self):
        manager = FailoverManager(circuit_breaker_threshold=1)
        manager.registrar_falha("authorized")
        providers = [
            {"alias": alias, "allowed": True, "requires_cost_authorization": True,
             "cost_scope": paid_scope(alias)} for alias in ("authorized", "other")
        ]
        for failure in ({"status": 503}, {"status": 429, "message": "quota exceeded"}):
            plan = manager.executar_failover(
                "job", failure, {}, providers, retry_safe=True,
                cost_authorized=True, cost_authorized_for="authorized",
                cost_authorized_scope=paid_scope("authorized"),
            )
            self.assertFalse(plan["sucesso"])
        plan = manager.executar_failover(
            "job", {"status": 503}, {}, providers, retry_safe=True,
            cost_authorized=True, cost_authorized_for="other", cost_authorized_scope=paid_scope("other"),
        )
        self.assertEqual(plan["novo_provedor"], "other")

    def test_same_paid_alias_requires_new_approval_for_any_context_change(self):
        approved = paid_scope("paid")
        manager = FailoverManager()
        alternative = {"alias": "paid", "allowed": True, "requires_cost_authorization": True}

        def plan(scope, proof):
            return manager.executar_failover(
                "job", {"status": 503}, {}, [{**alternative, "cost_scope": scope}],
                retry_safe=True, cost_authorized=True, cost_authorized_for="paid",
                cost_authorized_scope=proof,
            )

        self.assertFalse(plan(approved, None)["sucesso"])
        for changes in ({"alternative_id": "different-provider"}, {"configuration_revision": "cfg-2"},
                        {"pricing_revision": "quote-2"}, {"currency": "EUR"}, {"max_cost_minor": 101}):
            with self.subTest(changes=changes):
                updated = replace(approved, **changes)
                self.assertFalse(plan(updated, approved)["sucesso"])
                result = plan(updated, updated)
                self.assertTrue(result["sucesso"])
                self.assertTrue(all(result["cost_scope"][k] == v for k, v in changes.items()))

    def test_malformed_or_unmarked_paid_scope_is_refused(self):
        with self.assertRaises(ValueError):
            replace(paid_scope("paid"), max_cost_minor=True)
        manager = FailoverManager()
        approved = paid_scope("paid")
        for alternative in (
            {"alias": "paid", "allowed": True},
            {"alias": "paid", "allowed": True, "cost_scope": approved},
            {"alias": "paid", "allowed": True, "requires_cost_authorization": True, "cost_scope": "paid"},
        ):
            self.assertFalse(manager.executar_failover(
                "job", {"status": 503}, {}, [alternative],
                retry_safe=True, cost_authorized=True, cost_authorized_scope=approved,
            )["sucesso"])

    def test_scoped_quota_and_legacy_quota_work_without_ledger(self):
        manager = FailoverManager()
        providers = [{"alias": alias, "allowed": True} for alias in ("one", "two")]
        quota = {"status": 429, "message": "quota exceeded"}
        legacy = manager.executar_failover(
            "job", quota, {}, providers, retry_safe=True, cost_authorized=True
        )
        self.assertEqual(legacy["novo_provedor"], "one")
        scoped = manager.executar_failover(
            "job", quota, {}, providers, retry_safe=True,
            cost_authorized=True, cost_authorized_for="two",
        )
        self.assertEqual(scoped["novo_provedor"], "two")

    def test_non_finite_cooldown_is_rejected(self):
        for value in (float("nan"), float("inf"), 10**400):
            with self.assertRaises(ValueError):
                FailoverManager(cooldown_period=value)
