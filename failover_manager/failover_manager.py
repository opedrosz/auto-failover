"""Offline failover decision policy.

This module never contacts a provider, dispatches work, or authorizes a
retry. It classifies a caller-supplied failure description and, only when
the caller explicitly asserts that replay is safe and supplies a
pre-approved alternative, proposes that alternative. Quota exhaustion
additionally requires an explicit cost authorization: an allowed
alternative is not, by itself, financial authorization.

Guarantees are deliberately narrow. Circuit-breaker state is in-memory
and per instance; nothing here provides exactly-once execution, durable
custody across restarts, or operational security enforcement.
"""

from __future__ import annotations

import re
import sys
import threading
import time
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class CostScope:
    """Immutable quote and configuration approved for one paid alternative."""

    alias: str
    alternative_id: str
    configuration_revision: str
    pricing_revision: str
    currency: str
    max_cost_minor: int

    def __post_init__(self) -> None:
        if type(self.alias) is not str or not self.alias or self.alias != self.alias.strip():
            raise ValueError("use a canonical paid alias")
        for value in (self.alternative_id, self.configuration_revision, self.pricing_revision):
            if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value):
                raise ValueError("use stable opaque identifiers and revisions")
        if type(self.currency) is not str or not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("use a three-letter uppercase currency code")
        if type(self.max_cost_minor) is not int or self.max_cost_minor < 0:
            raise ValueError("use a nonnegative integer maximum in minor currency units")


class FailureCategory:
    """Stable category strings returned by ``categorizar_falha``."""

    QUOTA_EXCEEDED = "quota_excedida"
    HTTP_429 = "http_429"
    HTTP_5XX = "http_5xx"
    TIMEOUT = "timeout"
    CONNECTION_ERROR = "conexao_errada"
    CONTEXT_WINDOW = "contexto_excedido"
    AUTHENTICATION_FAILURE = "falha_autenticacao"
    CREDENTIAL_EXPIRED = "credencial_expirada"
    MODEL_UNAVAILABLE = "modelo_indisponivel"
    MODEL_INCOMPATIBLE = "modelo_incompativel"
    TOOLS_INCOMPATIBLE = "ferramentas_incompatibilidade"
    CONFIG_ERROR = "falha_configuracao"
    SECURITY_VIOLATION = "falha_seguranca"
    REFUSAL = "recusa"
    BILLING = "faturamento"
    MANUAL_INTERRUPTION = "interrupcao_manual"
    UNKNOWN = "nao_classificada"


_ALL_CATEGORIES = frozenset(
    value for name, value in vars(FailureCategory).items() if not name.startswith("_")
)
_TRANSIENT = frozenset(
    {
        FailureCategory.HTTP_429,
        FailureCategory.HTTP_5XX,
        FailureCategory.TIMEOUT,
        FailureCategory.CONNECTION_ERROR,
    }
)


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _phrase_pattern(*phrases: str) -> re.Pattern[str]:
    # Word boundaries: "auth" must not match inside another word.
    alternatives = "|".join(re.escape(_normalize(p)) for p in phrases)
    return re.compile(rf"(?<![a-z0-9])(?:{alternatives})(?![a-z0-9])")


_MANUAL = _phrase_pattern(
    "cancelled", "canceled", "cancelado", "cancelada", "stopped by user",
    "manual interruption", "interrupcao manual", "user cancelled",
    "user canceled", "abortado pelo usuario",
)
_REFUSAL = _phrase_pattern(
    "refusal", "policy refusal", "refused by policy", "content filter",
    "content_filter", "recusa", "recusado", "recusada",
    "safety refusal", "blocked by policy", "bloqueado por politica",
)
_SECURITY = _phrase_pattern(
    "security violation", "security error", "violacao de seguranca",
    "falha de seguranca", "unsafe content", "conteudo inseguro",
    "prompt injection", "injecao de prompt", "security", "seguranca", "safety",
)
_CREDENTIAL_EXPIRED = _phrase_pattern(
    "credential expired", "expired credential", "expired token",
    "token expirado", "credencial expirada", "expired key",
    "chave expirada", "api key expired",
)
_AUTH = _phrase_pattern(
    "authentication failed", "auth failed", "unauthorized",
    "invalid api key", "invalid_key", "invalid credentials",
    "credenciais invalidas", "autenticacao falhou", "nao autorizado",
    "permission denied", "permissao negada", "forbidden", "auth",
)
_BILLING = _phrase_pattern(
    "billing", "payment required", "insufficient funds",
    "insufficient balance", "insufficient credits", "saldo insuficiente",
    "creditos insuficientes", "faturamento", "cobranca", "payment failed",
    "falha no pagamento", "card declined", "cartao recusado",
)
_QUOTA = _phrase_pattern(
    "quota exceeded", "quota excedida", "daily quota", "monthly quota",
    "limite diario", "limite mensal", "quota exhausted", "cota esgotada",
    "usage limit reached", "limite de uso atingido",
)
_CONTEXT = _phrase_pattern(
    "context window", "janela de contexto", "context length exceeded",
    "max tokens exceeded", "contexto excedido", "prompt too long",
)
_TOOLS = _phrase_pattern(
    "tools not supported", "ferramentas nao suportadas",
    "incompatible with tools", "incompativel com ferramentas",
    "tool_choice invalido",
)
_MODEL_UNAVAILABLE = _phrase_pattern(
    "model unavailable", "model not available", "modelo indisponivel",
    "modelo nao disponivel", "model out of service", "model overloaded",
)
_MODEL_INCOMPATIBLE = _phrase_pattern(
    "model incompatible", "modelo incompativel", "unsupported model",
    "modelo nao suportado",
)
_CONFIG = _phrase_pattern(
    "configuration error", "config error", "erro de configuracao",
    "malformed request", "invalid request", "requisicao invalida",
    "parsing error", "erro de parsing",
)
_TIMEOUT = _phrase_pattern(
    "timeout", "time out", "timed out", "request timed out",
    "tempo esgotado", "deadline exceeded",
)
_CONNECTION = _phrase_pattern(
    "connection failed", "connection error", "connection refused",
    "connection reset", "network error", "unreachable",
    "falha de conexao", "erro de conexao", "rede indisponivel",
)
_RATE_LIMIT = _phrase_pattern(
    "rate limit", "rate_limit", "too many requests", "retry-after",
    "limite de requisicoes", "muitas requisicoes",
)


def _normalize_status(value: Any) -> int | None:
    """Accept an int status or a digit string; reject bool/float/other."""
    if type(value) is int:
        status = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]{3}", value.strip()):
        status = int(value.strip())
    else:
        return None
    return status if 100 <= status <= 599 else None


class FailoverManager:
    """Return a failover plan. The caller controls execution and safety.

    ``clock`` must return monotonic seconds and is injectable for tests.
    One instance is safe to share between threads for circuit-breaker
    bookkeeping; the decision itself performs no I/O.
    """

    def __init__(
        self,
        base_dir: Any = None,  # Backward compatibility; unused.
        *,
        clock: Callable[[], float] = time.monotonic,
        max_retries: int = 6,
        circuit_breaker_threshold: int = 3,
        cooldown_period: float = 30.0,
        half_open_probe_timeout: float = 30.0,
    ) -> None:
        if not callable(clock):
            raise ValueError("clock must be callable")
        if type(max_retries) is not int or max_retries < 0:
            raise ValueError("max_retries must be a nonnegative integer")
        if type(circuit_breaker_threshold) is not int or circuit_breaker_threshold < 1:
            raise ValueError("circuit_breaker_threshold must be a positive integer")
        for name, value in (
            ("cooldown_period", cooldown_period),
            ("half_open_probe_timeout", half_open_probe_timeout),
        ):
            if (type(value) not in (int, float) or not 0 <= value <= sys.float_info.max):
                raise ValueError(f"{name} must be finite and nonnegative")
        self.clock = clock
        self.max_retries = max_retries
        self.circuit_breaker_threshold = circuit_breaker_threshold
        self.cooldown_period = float(cooldown_period)
        self.half_open_probe_timeout = float(half_open_probe_timeout)
        self.failure_counts: dict[str, int] = {}
        self.open_until: dict[str, float] = {}
        self._half_open_probe_since: dict[str, float] = {}
        self._lock = threading.RLock()

    def categorizar_falha(self, erro_info: Any) -> str:
        """Classify a failure description into a ``FailureCategory``.

        Accepts a mapping with optional ``status``/``code``/``message``/
        ``type``, an exception, or a plain string. Anything else is
        ``UNKNOWN``, which never justifies a switch. Recognized blocking
        signals take precedence over transient status codes.
        """
        status: int | None = None
        texts: list[str] = []
        if isinstance(erro_info, Mapping):
            status = _normalize_status(erro_info.get("status"))
            if status is None:
                status = _normalize_status(erro_info.get("code"))
            for key in ("message", "type", "code"):
                value = erro_info.get(key)
                if isinstance(value, str):
                    texts.append(value)
                elif value is not None and key != "code":
                    return FailureCategory.UNKNOWN
            if not texts and status is None:
                return FailureCategory.UNKNOWN
        elif isinstance(erro_info, BaseException):
            texts.append(str(erro_info))
            texts.append(type(erro_info).__name__)
        elif isinstance(erro_info, str):
            if not erro_info.strip():
                return FailureCategory.UNKNOWN
            texts.append(erro_info)
        else:
            return FailureCategory.UNKNOWN

        detail = _normalize(" ".join(texts))

        if _MANUAL.search(detail):
            return FailureCategory.MANUAL_INTERRUPTION
        if _REFUSAL.search(detail):
            return FailureCategory.REFUSAL
        if _SECURITY.search(detail):
            return FailureCategory.SECURITY_VIOLATION
        if _CREDENTIAL_EXPIRED.search(detail):
            return FailureCategory.CREDENTIAL_EXPIRED
        if status in (401, 403) or _AUTH.search(detail):
            return FailureCategory.AUTHENTICATION_FAILURE
        if status == 402 or _BILLING.search(detail):
            return FailureCategory.BILLING
        if _QUOTA.search(detail):
            return FailureCategory.QUOTA_EXCEEDED
        if status == 429 or _RATE_LIMIT.search(detail):
            return FailureCategory.HTTP_429
        if _CONTEXT.search(detail):
            return FailureCategory.CONTEXT_WINDOW
        if _TOOLS.search(detail):
            return FailureCategory.TOOLS_INCOMPATIBLE
        if _MODEL_UNAVAILABLE.search(detail):
            return FailureCategory.MODEL_UNAVAILABLE
        if _MODEL_INCOMPATIBLE.search(detail):
            return FailureCategory.MODEL_INCOMPATIBLE
        if _CONFIG.search(detail) or status in (400, 404, 409, 422):
            return FailureCategory.CONFIG_ERROR
        if _TIMEOUT.search(detail) or status in (408, 504):
            return FailureCategory.TIMEOUT
        if _CONNECTION.search(detail):
            return FailureCategory.CONNECTION_ERROR
        if status is not None and 500 <= status <= 599:
            return FailureCategory.HTTP_5XX
        return FailureCategory.UNKNOWN

    @staticmethod
    def _valid_alias(alias: Any) -> str | None:
        if isinstance(alias, str) and alias.strip():
            return alias.strip()
        return None

    def registrar_falha(self, alias_provedor: Any, categoria_falha: Any = None,
                        detalhes: Any = None) -> dict[str, Any]:
        """Record one failure; open the circuit at the threshold.

        A failure during a half-open probe reopens the circuit.
        """
        alias = self._valid_alias(alias_provedor)
        if alias is None:
            raise ValueError("alias_provedor must be a nonempty string")
        category = (
            categoria_falha
            if isinstance(categoria_falha, str) and categoria_falha in _ALL_CATEGORIES
            else FailureCategory.UNKNOWN
        )
        with self._lock:
            total = self.failure_counts.get(alias, 0) + 1
            self.failure_counts[alias] = total
            self._half_open_probe_since.pop(alias, None)
            if total >= self.circuit_breaker_threshold:
                self.open_until[alias] = self.clock() + self.cooldown_period
            return {
                "falhas_consecutivas": total,
                "categoria": category,
                "circuit_breaker_ativo": alias in self.open_until,
            }

    def registrar_sucesso(self, alias_provedor: Any) -> None:
        """Record success: close the circuit and clear failure history."""
        alias = self._valid_alias(alias_provedor)
        if alias is None:
            raise ValueError("alias_provedor must be a nonempty string")
        with self._lock:
            self.failure_counts.pop(alias, None)
            self.open_until.pop(alias, None)
            self._half_open_probe_since.pop(alias, None)

    def resetar_provedor(self, alias_provedor: Any) -> None:
        """Forget all circuit state for one provider."""
        self.registrar_sucesso(alias_provedor)

    def pode_executar(self, alias_provedor: Any) -> tuple[bool, str]:
        """Whether ``alias`` may be tried now.

        After cooldown, exactly one caller claims the half-open probe;
        others are refused until the probe resolves via
        ``registrar_sucesso``/``registrar_falha`` or times out, in which
        case the circuit reopens instead of admitting more work.
        """
        alias = self._valid_alias(alias_provedor)
        if alias is None:
            return False, "alias_invalido"
        with self._lock:
            now = self.clock()
            probe_since = self._half_open_probe_since.get(alias)
            if probe_since is not None:
                if now - probe_since < self.half_open_probe_timeout:
                    return False, "half_open_probe_em_andamento"
                del self._half_open_probe_since[alias]
                self.open_until[alias] = now + self.cooldown_period
                return False, "circuit_breaker_ativo"
            until = self.open_until.get(alias)
            if until is None:
                return True, "ok"
            if now < until:
                return False, "circuit_breaker_ativo"
            del self.open_until[alias]
            self._half_open_probe_since[alias] = now
            return True, "half_open_probe"

    def executar_failover(
        self,
        task_id: Any,
        motivo_falha: Any,
        contexto_atual: Any,
        provedores_alternativos: Any = None,
        *,
        retry_safe: Any = False,
        cost_authorized: Any = False,
        cost_authorized_for: str | None = None,
        attempt: Any = 0,
        outcome_uncertain: Any = False,
        cost_authorized_scope: CostScope | None = None,
    ) -> dict[str, Any]:
        """Propose the first eligible alternative, or suspend.

        Requires ``retry_safe is True``, budget remaining, a transient
        category -- or quota exhaustion with ``cost_authorized is
        True`` -- and an alternative explicitly ``allowed is True``,
        different from the current provider, passing the circuit
        breaker. A paid alternative requires exact caller approval of its
        alias, provider identity, configuration and quote in a CostScope.
        An alias supplied for quota also restricts the legacy quota policy.
        Malformed alternatives
        suspend safely; a
        malformed ``task_id``/``attempt`` raises ``ValueError``.
        Never dispatches anything.
        """
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("task_id must be a nonempty string")
        if type(attempt) is not int or attempt < 0:
            raise ValueError("attempt must be a nonnegative integer")

        category = self.categorizar_falha(motivo_falha)

        def stop(reason: str) -> dict[str, Any]:
            return {
                "sucesso": False,
                "acao": "suspender_tarefa",
                "categoria": category,
                "motivo": reason,
            }

        if outcome_uncertain is not False:
            return stop("efeito_anterior_incerto")
        if retry_safe is not True:
            return stop("retry_nao_autorizado")
        if attempt >= self.max_retries:
            return stop("orcamento_de_tentativas_esgotado")
        authorized_alias = self._valid_alias(cost_authorized_for)
        if cost_authorized_for is not None and authorized_alias is None:
            return stop("autorizacao_de_custo_necessaria")
        if cost_authorized_scope is not None:
            if type(cost_authorized_scope) is not CostScope or (
                authorized_alias is not None and authorized_alias != cost_authorized_scope.alias
            ):
                return stop("autorizacao_de_custo_necessaria")
            authorized_alias = cost_authorized_scope.alias
        if category == FailureCategory.QUOTA_EXCEEDED:
            if cost_authorized is not True:
                return stop("autorizacao_de_custo_necessaria")
        elif category not in _TRANSIENT:
            return stop("categoria_nao_transitoria")

        current = None
        if isinstance(contexto_atual, Mapping):
            current = self._valid_alias(contexto_atual.get("current"))

        if provedores_alternativos is None:
            alternatives: Iterable[Any] = ()
        elif isinstance(provedores_alternativos, (str, bytes, Mapping)):
            return stop("alternativas_invalidas")
        else:
            try:
                alternatives = list(provedores_alternativos)
            except TypeError:
                return stop("alternativas_invalidas")

        seen: set[str] = set()
        cost_blocked = False
        for provider in alternatives:
            if not isinstance(provider, Mapping):
                continue
            alias = self._valid_alias(provider.get("alias"))
            if alias is None or alias in seen:
                continue
            seen.add(alias)
            if provider.get("allowed") is not True:
                continue
            if current is not None and alias == current:
                continue
            requires_cost = provider.get("requires_cost_authorization", False)
            offered_scope = provider.get("cost_scope")
            paid = (
                requires_cost is not False or "cost_scope" in provider
                or (cost_authorized_scope is not None and alias == cost_authorized_scope.alias)
            )
            if paid:
                if (
                    requires_cost is not True or cost_authorized is not True
                    or type(offered_scope) is not CostScope or offered_scope.alias != alias
                    or offered_scope != cost_authorized_scope
                ):
                    cost_blocked = True
                    continue
            if (category == FailureCategory.QUOTA_EXCEEDED and authorized_alias is not None
                    and authorized_alias != alias):
                cost_blocked = True
                continue
            allowed_now, _reason = self.pode_executar(alias)
            if allowed_now:
                proposal = {
                    "sucesso": True,
                    "acao": "trocar_provedor",
                    "novo_provedor": alias,
                    "categoria": category,
                    "motivo": "alternativa_elegivel",
                }
                if paid:
                    proposal["cost_scope"] = asdict(offered_scope)
                return proposal
        return stop("autorizacao_de_custo_necessaria" if cost_blocked else "sem_alternativa_elegivel")
