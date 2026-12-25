import unittest
from tempfile import TemporaryDirectory

from failover_manager.failover_manager import FailoverManager
from supervisor.supervisor import Supervisor


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.manager = FailoverManager(clock=lambda: self.now)
        self.providers = [{"alias": "alpha", "allowed": True},
                          {"alias": "beta", "allowed": True}]

    def plan(self, error, allowed=True, attempt=0):
        return self.manager.executar_failover(
            "batch", error, {"current": "alpha"}, self.providers,
            retry_safe=allowed, attempt=attempt)

    def test_transient_failure(self):
        self.assertEqual(self.plan({"status": 503})["novo_provedor"], "beta")

    def test_default_safe(self):
        result = self.manager.executar_failover("id", {"status": 429}, {}, self.providers)
        self.assertFalse(result["sucesso"])

    def test_requires_explicit_consent(self):
        for value in ("true", 1, False):
            self.assertFalse(self.plan({"status": 503}, value)["sucesso"])

    def test_only_explicitly_allowed_alternative(self):
        self.providers[1].pop("allowed")
        self.assertFalse(self.plan({"status": 503})["sucesso"])

    def test_stop_takes_precedence(self):
        for status in (429, 503):
            for msg in ("refusal", "billing", "security", "cancelled", "auth",
                        "safety", "expired token", "recusa"):
                with self.subTest(status=status, msg=msg):
                    self.assertFalse(self.plan({"status": status, "message": msg})["sucesso"])

    def test_non_retryable(self):
        for error in (None, {}, {"status": 401}, {"status": 403}, {"message": "other"}):
            self.assertFalse(self.plan(error)["sucesso"])

    def test_retry_budget(self):
        self.assertFalse(self.plan({"status": 429}, attempt=6)["sucesso"])
        with self.assertRaises(ValueError):
            self.plan({"status": 429}, attempt=-1)

    def test_circuit_reopens_after_cooldown(self):
        for _ in range(3):
            self.manager.registrar_falha("beta", "timeout")
        self.now = 29
        self.assertFalse(self.plan({"status": 503})["sucesso"])
        self.now = 30
        self.assertTrue(self.plan({"status": 503})["sucesso"])

    def test_no_process_adapter_by_default(self):
        with TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeError):
                Supervisor(directory).iniciar_processo(["fixture"], "test")
