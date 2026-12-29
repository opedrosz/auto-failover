"""Unit and adversarial tests for the supported failover policy.

These tests exercise the real policy only -- no provider doubles, no
network, no processes. Fixture-only and tautological legacy scenarios
were removed with the legacy surface in 2.0.0-rc.1.
"""

import threading
import unittest

from failover_manager import FailureCategory, FailoverManager


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.manager = FailoverManager(clock=lambda: self.now)
        self.providers = [
            {"alias": "alpha", "allowed": True},
            {"alias": "beta", "allowed": True},
        ]

    def plan(self, error, *, retry_safe=True, attempt=0, providers=None,
             context=None, cost_authorized=False):
        return self.manager.executar_failover(
            "batch", error,
            {"current": "alpha"} if context is None else context,
            self.providers if providers is None else providers,
            retry_safe=retry_safe, attempt=attempt,
            cost_authorized=cost_authorized,
        )

    # -- basic decisions -------------------------------------------------

    def test_transient_failure_proposes_alternative(self):
        result = self.plan({"status": 503})
        self.assertTrue(result["sucesso"])
        self.assertEqual(result["novo_provedor"], "beta")
        self.assertEqual(result["categoria"], FailureCategory.HTTP_5XX)

    def test_status_string_is_normalized(self):
        self.assertTrue(self.plan({"status": "503"})["sucesso"])
        self.assertTrue(self.plan({"status": " 429 "})["sucesso"])
        self.assertEqual(
            self.manager.categorizar_falha({"code": "503"}),
            FailureCategory.HTTP_5XX,
        )

    def test_status_bool_float_and_out_of_range_are_unknown(self):
        for status in (True, 503.0, 99, 600, "50x", None):
            with self.subTest(status=status):
                self.assertFalse(self.plan({"status": status})["sucesso"])
                self.assertEqual(
                    self.manager.categorizar_falha({"status": status}),
                    FailureCategory.UNKNOWN,
                )

    def test_default_is_not_retry_safe(self):
        result = self.manager.executar_failover(
            "id", {"status": 429}, {}, self.providers)
        self.assertFalse(result["sucesso"])
        self.assertEqual(result["motivo"], "retry_nao_autorizado")

    def test_retry_consent_must_be_exactly_true(self):
        for value in ("true", 1, False, None, [True]):
            with self.subTest(value=value):
                self.assertFalse(self.plan({"status": 503}, retry_safe=value)["sucesso"])

    def test_only_explicitly_allowed_alternative(self):
        for allowed in (None, 1, "true", False):
            providers = [{"alias": "beta", "allowed": allowed}]
            with self.subTest(allowed=allowed):
                self.assertFalse(self.plan({"status": 503}, providers=providers)["sucesso"])

    def test_current_provider_is_never_proposed(self):
        providers = [{"alias": "alpha", "allowed": True}]
        self.assertFalse(self.plan({"status": 503}, providers=providers)["sucesso"])

    def test_first_eligible_alternative_wins(self):
        providers = [
            {"alias": "beta", "allowed": False},
            {"alias": "gamma", "allowed": True},
            {"alias": "delta", "allowed": True},
        ]
        self.assertEqual(
            self.plan({"status": 503}, providers=providers)["novo_provedor"],
            "gamma",
        )

    def test_retry_budget_and_attempt_validation(self):
        self.assertTrue(self.plan({"status": 429}, attempt=5)["sucesso"])
        result = self.plan({"status": 429}, attempt=6)
        self.assertFalse(result["sucesso"])
        self.assertEqual(result["motivo"], "orcamento_de_tentativas_esgotado")
        for attempt in (-1, True, 1.5, "1"):
            with self.subTest(attempt=attempt), self.assertRaises(ValueError):
                self.plan({"status": 429}, attempt=attempt)

    def test_task_id_validation(self):
        for task_id in ("", "  ", None, 42):
            with self.subTest(task_id=task_id), self.assertRaises(ValueError):
                self.manager.executar_failover(
                    task_id, {"status": 503}, {}, self.providers, retry_safe=True)

    # -- classification ----------------------------------------------------

    def test_blocking_signals_beat_transient_status(self):
        cases = {
            "policy refusal": FailureCategory.REFUSAL,
            "recusa do provedor": FailureCategory.REFUSAL,
            "security violation": FailureCategory.SECURITY_VIOLATION,
            "falha de segurança": FailureCategory.SECURITY_VIOLATION,
            "billing required": FailureCategory.BILLING,
            "saldo insuficiente": FailureCategory.BILLING,
            "cancelled by user": FailureCategory.MANUAL_INTERRUPTION,
            "authentication failed": FailureCategory.AUTHENTICATION_FAILURE,
            "expired token": FailureCategory.CREDENTIAL_EXPIRED,
        }
        for message, category in cases.items():
            with self.subTest(message=message):
                result = self.plan({"status": 503, "message": message})
                self.assertFalse(result["sucesso"])
                self.assertEqual(result["categoria"], category)

    def test_billing_is_its_own_category(self):
        self.assertEqual(
            self.manager.categorizar_falha({"status": 402}),
            FailureCategory.BILLING,
        )
        self.assertEqual(
            self.manager.categorizar_falha({"status": 429, "message": "billing"}),
            FailureCategory.BILLING,
        )

    def test_no_substring_false_positives(self):
        # "auth" inside another word and unrelated words containing
        # blocking substrings must not block a transient switch.
        for message in (
            "authorisation-note attached; upstream unavailable",
            "authoritative source timed out",
            "cancellation policy document fetched; gateway error",
        ):
            with self.subTest(message=message):
                self.assertTrue(
                    self.plan({"status": 503, "message": message})["sucesso"])

    def test_whole_word_blocking_signals_still_block(self):
        for message in ("auth", "security", "safety", "refusal", "recusa"):
            with self.subTest(message=message):
                self.assertFalse(
                    self.plan({"status": 503, "message": message})["sucesso"])

    def test_transient_text_categories(self):
        cases = {
            "request timed out": FailureCategory.TIMEOUT,
            "tempo esgotado": FailureCategory.TIMEOUT,
            "connection refused": FailureCategory.CONNECTION_ERROR,
            "falha de conexão": FailureCategory.CONNECTION_ERROR,
            "rate limit": FailureCategory.HTTP_429,
            "too many requests": FailureCategory.HTTP_429,
        }
        for message, category in cases.items():
            with self.subTest(message=message):
                self.assertEqual(
                    self.manager.categorizar_falha({"message": message}), category)
                self.assertTrue(self.plan({"message": message})["sucesso"])

    def test_non_transient_categories_never_switch(self):
        errors = [
            None, {}, {"status": 401}, {"status": 403}, {"status": 400},
            {"message": "context window exceeded"},
            {"message": "model unavailable"},
            {"message": "tools not supported"},
            {"message": "something entirely new"},
            42, ["status", 503], object(),
        ]
        for error in errors:
            with self.subTest(error=repr(error)):
                self.assertFalse(self.plan(error)["sucesso"])

    def test_malformed_error_fields_fail_closed(self):
        for error in (
            {"status": 503, "message": 123},
            {"status": 503, "type": ["x"]},
            {"message": None, "status": "abc"},
        ):
            with self.subTest(error=error):
                self.assertEqual(
                    self.manager.categorizar_falha(error),
                    FailureCategory.UNKNOWN,
                )
                self.assertFalse(self.plan(error)["sucesso"])

    def test_exception_and_string_inputs(self):
        self.assertEqual(
            self.manager.categorizar_falha(TimeoutError("timed out")),
            FailureCategory.TIMEOUT,
        )
        self.assertEqual(
            self.manager.categorizar_falha("connection error"),
            FailureCategory.CONNECTION_ERROR,
        )
        self.assertEqual(
            self.manager.categorizar_falha(""),
            FailureCategory.UNKNOWN,
        )

    # -- quota and cost authorization ---------------------------------------

    def test_quota_requires_explicit_cost_authorization(self):
        error = {"message": "quota exceeded"}
        result = self.plan(error)
        self.assertFalse(result["sucesso"])
        self.assertEqual(result["categoria"], FailureCategory.QUOTA_EXCEEDED)
        self.assertEqual(result["motivo"], "autorizacao_de_custo_necessaria")
        # Allowed alternative alone is not financial authorization, and
        # truthy values do not substitute for exact True.
        for value in (1, "true", None):
            with self.subTest(value=value):
                self.assertFalse(
                    self.plan(error, cost_authorized=value)["sucesso"])
        approved = self.plan(error, cost_authorized=True)
        self.assertTrue(approved["sucesso"])
        self.assertEqual(approved["novo_provedor"], "beta")

    def test_quota_still_requires_retry_consent_and_allowed(self):
        error = {"status": 429, "message": "monthly quota exceeded"}
        self.assertFalse(
            self.plan(error, retry_safe=False, cost_authorized=True)["sucesso"])
        providers = [{"alias": "beta", "allowed": False}]
        self.assertFalse(
            self.plan(error, providers=providers, cost_authorized=True)["sucesso"])

    def test_plain_rate_limit_is_not_quota(self):
        result = self.plan({"status": 429, "message": "rate limit"})
        self.assertTrue(result["sucesso"])
        self.assertEqual(result["categoria"], FailureCategory.HTTP_429)

    # -- malformed context and alternatives ---------------------------------

    def test_malformed_context_and_alternatives_suspend_safely(self):
        # Context None: no current provider known; decision still works.
        self.assertTrue(self.plan({"status": 503}, context=None)["sucesso"])
        self.assertTrue(self.plan({"status": 503}, context="alpha")["sucesso"])
        for providers in ("beta", {"alias": "beta"}, 42, []):
            with self.subTest(providers=providers):
                self.assertFalse(
                    self.plan({"status": 503}, providers=providers)["sucesso"])

    def test_none_alternatives_suspend(self):
        result = self.manager.executar_failover(
            "batch", {"status": 503}, {"current": "alpha"}, None,
            retry_safe=True)
        self.assertFalse(result["sucesso"])

    def test_malformed_alternative_entries_are_skipped(self):
        providers = [
            "beta", None, 42, {"allowed": True},
            {"alias": "  ", "allowed": True},
            {"alias": "beta", "allowed": True},
            {"alias": "beta", "allowed": True},
        ]
        result = self.plan({"status": 503}, providers=providers)
        self.assertTrue(result["sucesso"])
        self.assertEqual(result["novo_provedor"], "beta")

    def test_generator_of_alternatives_is_consumed_once(self):
        providers = (p for p in [{"alias": "beta", "allowed": True}])
        self.assertTrue(self.plan({"status": 503}, providers=providers)["sucesso"])

    # -- circuit breaker ------------------------------------------------------

    def test_circuit_opens_at_threshold_and_blocks(self):
        for _ in range(3):
            self.manager.registrar_falha("beta", FailureCategory.TIMEOUT)
        self.now = 29.0
        self.assertFalse(self.plan({"status": 503})["sucesso"])
        self.assertEqual(self.manager.pode_executar("beta"),
                         (False, "circuit_breaker_ativo"))

    def test_half_open_admits_exactly_one_probe(self):
        for _ in range(3):
            self.manager.registrar_falha("beta", FailureCategory.TIMEOUT)
        self.now = 30.0
        self.assertEqual(self.manager.pode_executar("beta"),
                         (True, "half_open_probe"))
        self.assertEqual(self.manager.pode_executar("beta"),
                         (False, "half_open_probe_em_andamento"))
        # A proposal must not consume a second probe for the same alias.
        self.assertFalse(self.plan({"status": 503})["sucesso"])

    def test_half_open_success_closes_and_failure_reopens(self):
        for _ in range(3):
            self.manager.registrar_falha("beta", FailureCategory.TIMEOUT)
        self.now = 30.0
        self.assertTrue(self.plan({"status": 503})["sucesso"])  # probe
        self.manager.registrar_sucesso("beta")
        self.assertEqual(self.manager.pode_executar("beta"), (True, "ok"))
        self.assertEqual(self.manager.failure_counts.get("beta", 0), 0)

        for _ in range(3):
            self.manager.registrar_falha("beta", FailureCategory.TIMEOUT)
        self.now = 60.0
        self.assertTrue(self.plan({"status": 503})["sucesso"])  # probe
        self.manager.registrar_falha("beta", FailureCategory.TIMEOUT)
        self.now = 89.0
        self.assertFalse(self.plan({"status": 503})["sucesso"])
        self.now = 90.0
        self.assertTrue(self.plan({"status": 503})["sucesso"])

    def test_abandoned_probe_reopens_circuit(self):
        for _ in range(3):
            self.manager.registrar_falha("beta", FailureCategory.TIMEOUT)
        self.now = 30.0
        self.assertTrue(self.manager.pode_executar("beta")[0])
        self.now = 61.0  # probe timeout (30s) exceeded without resolution
        self.assertEqual(self.manager.pode_executar("beta"),
                         (False, "circuit_breaker_ativo"))
        self.now = 91.0
        self.assertEqual(self.manager.pode_executar("beta"),
                         (True, "half_open_probe"))

    def test_concurrent_failure_registration_counts_exactly(self):
        manager = FailoverManager(clock=lambda: 0.0,
                                  circuit_breaker_threshold=10_000)
        threads = [
            threading.Thread(
                target=lambda: [manager.registrar_falha("beta", "timeout")
                                for _ in range(50)])
            for _ in range(8)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        self.assertEqual(manager.failure_counts["beta"], 400)

    def test_concurrent_half_open_claims_exactly_one_probe(self):
        manager = FailoverManager(clock=lambda: self.now)
        for _ in range(3):
            manager.registrar_falha("beta", FailureCategory.TIMEOUT)
        self.now = 30.0
        results = []
        threads = [
            threading.Thread(target=lambda: results.append(manager.pode_executar("beta")[0]))
            for _ in range(16)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 15)

    def test_constructor_and_alias_validation(self):
        for kwargs in (
            {"clock": None}, {"max_retries": -1}, {"max_retries": True},
            {"circuit_breaker_threshold": 0}, {"cooldown_period": -1},
            {"half_open_probe_timeout": "30"},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                FailoverManager(**kwargs)
        for alias in ("", " ", None, 42):
            with self.subTest(alias=alias):
                with self.assertRaises(ValueError):
                    self.manager.registrar_falha(alias, "timeout")
                self.assertEqual(self.manager.pode_executar(alias),
                                 (False, "alias_invalido"))

    def test_unknown_failure_category_is_normalized(self):
        result = self.manager.registrar_falha("beta", "categoria-inventada")
        self.assertEqual(result["categoria"], FailureCategory.UNKNOWN)
        self.assertEqual(result["falhas_consecutivas"], 1)
        self.assertFalse(result["circuit_breaker_ativo"])


if __name__ == "__main__":
    unittest.main()
