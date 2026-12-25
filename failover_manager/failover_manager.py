"""Offline decision support for trusted, synthetic provider descriptions."""
import time

class FailureCategory:
    """Categorias de falha definidas na seção 8 V1.0.3."""

    # Categorias operacionais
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
    MANUAL_INTERRUPTION = "interrupcao_manual"
    UNKNOWN = "nao_classificada"

class FailoverManager:
    """Return a plan. The caller controls execution and retry safety."""

    def __init__(self, base_dir=None, *, clock=time.monotonic):
        self.clock = clock
        self.max_retries = 6
        self.circuit_breaker_threshold = 3
        self.cooldown_period = 30
        self.failure_counts = {}
        self.open_until = {}

    def categorizar_falha(self, erro_info):
        """
        Categorizar uma falha-baseada-em-erro nas categorias definidas.

        Args:
            erro_info: dict ou exceção com informações do erro

        Returns:
            str: categoria da falha
        """
        if not erro_info:
            return FailureCategory.UNKNOWN

        # Tratar dict com informacoes de erro
        if isinstance(erro_info, dict):
            mensagem = str(erro_info.get("message", "")).lower()
            tipo = str(erro_info.get("type", "")).lower()
            status = erro_info.get("status", None)
            code = erro_info.get("code", None)
        else:
            # Tratar excecao Python
            mensagem = str(erro_info).lower()
            tipo = type(erro_info).__name__.lower()
            status = None
            code = None

        # Blocking signals take precedence over transient status codes.
        detail = f"{mensagem} {tipo} {code}".lower()
        if any(x in detail for x in ("security", "seguranca", "segurança", "policy",
                                     "refus", "recusa", "content_filter", "safety")):
            return FailureCategory.SECURITY_VIOLATION
        if any(x in detail for x in ("cancel", "interrupt", "stopped by user")):
            return FailureCategory.MANUAL_INTERRUPTION
        if str(status) in ("401", "403") or str(code) in ("401", "403") or any(
                x in detail for x in ("auth", "invalid api key", "invalid_key")):
            return FailureCategory.AUTHENTICATION_FAILURE
        if any(x in detail for x in ("credential", "token expirado", "expired token")):
            return FailureCategory.CREDENTIAL_EXPIRED
        if any(x in detail for x in ("billing", "cost", "payment", "cobranca")):
            return FailureCategory.UNKNOWN

        # 1. HTTP 429 - Rate Limit
        if status == 429 or (code and str(code) == "429") or "retry-after" in mensagem:
            return FailureCategory.HTTP_429

        # 2. Cota esgotada (diária ou mensal)
        if any(kw in mensagem for kw in ["quota exceeded", "daily quota", "monthly quota",
                                          "limite diario", "limite mensal", "quota excedida"]):
            # Verificar se eh diaria ou mensal
            if any(kw in mensagem for kw in ["daily", "diario", "day"]):
                return FailureCategory.QUOTA_EXCEEDED
            else:
                return FailureCategory.QUOTA_EXCEEDED  # Pode ser mensal tbm

        # 3. Erros HTTP 5xx
        if status and isinstance(status, int) and 500 <= status < 600:
            return FailureCategory.HTTP_5XX

        # 4. Timeout
        if any(kw in mensagem for kw in ["timeout", "time out", "request timed out", "timed out"]):
            return FailureCategory.TIMEOUT

        # 5. Falha de conexao
        if any(kw in mensagem for kw in ["connection failed", "connection error",
                                          "unreachable", "network error"]):
            return FailureCategory.CONNECTION_ERROR

        # 6. Limite de contexto/janela excedido
        if any(kw in mensagem for kw in ["context window", "janela de contexto",
                                          "context length exceeded", "max tokens exceeded"]):
            return FailureCategory.CONTEXT_WINDOW

        # 7. Falha de autenticacao
        if status in (401, 403):
            return FailureCategory.AUTHENTICATION_FAILURE
        if any(kw in mensagem for kw in ["authentication failed", "auth failed",
                                          "invalid api key", "invalid_key",
                                          "401", "unauthorized", "autenticao falhou"]):
            return FailureCategory.AUTHENTICATION_FAILURE

        # 8. Credencial expirada
        if any(kw in mensagem for kw in ["credential expired", "expired key", "token expirado",
                                          "expired token"]):
            return FailureCategory.CREDENTIAL_EXPIRED

        # 9. Modelo indisponivel
        if any(kw in mensagem for kw in ["model unavailable", "model not available",
                                          "modelo nao disponivel", "model out of service"]):
            return FailureCategory.MODEL_UNAVAILABLE

        # 10. Modelo incompatível (ferramentas, etc.)
        if any(kw in mensagem for kw in ["tools not supported", "ferramentas nao suportadas",
                                          "incompatible with tools", "tool_choice nao valido",
                                          "modelo nao suporta ferramentas"]):
            return FailureCategory.TOOLS_INCOMPATIBLE

        # 11. Falha de seguranca
        if any(kw in mensagem for kw in ["security", "seguranca", "security error",
                                          "security violation"]):
            return FailureCategory.SECURITY_VIOLATION

        # 12. Interrupcao manual
        if any(kw in mensagem for kw in ["interrupt", "manual interrupt",
                                          "interrupt manual", "stopped by user", "cancelled"]):
            return FailureCategory.MANUAL_INTERRUPTION

        # 13. Falha de configuracao
        if any(kw in mensagem for kw in ["configuration error", "config error",
                                          "malformed request", "parsing error"]):
            return FailureCategory.CONFIG_ERROR

        # 14. Possibilidade de cobranca
        if any(kw in mensagem for kw in ["cost", "cobranca", "faturamento", "billing",
                                          "pay-per-use", "estimated cost", "cobranca futura"]):
            return FailureCategory.UNKNOWN  # Tratar com cuidado - nao trocar automaticamente

        # 15. Qualquer outra coisa nao classificada
        return FailureCategory.UNKNOWN

    def registrar_falha(self, alias_provedor, categoria_falha, detalhes=None):
        total = self.failure_counts.get(alias_provedor, 0) + 1
        self.failure_counts[alias_provedor] = total
        if total >= self.circuit_breaker_threshold:
            self.open_until[alias_provedor] = self.clock() + self.cooldown_period
        return {"falhas_consecutivas": total, "categoria": categoria_falha,
                "circuit_breaker_ativo": alias_provedor in self.open_until}

    def resetar_provedor(self, alias_provedor):
        self.failure_counts.pop(alias_provedor, None)
        self.open_until.pop(alias_provedor, None)

    def pode_executar(self, alias_provedor):
        if alias_provedor in self.open_until:
            if self.clock() < self.open_until[alias_provedor]:
                return False, "circuit_breaker_ativo"
            self.resetar_provedor(alias_provedor)
        return True, "ok"

    def executar_failover(self, task_id, motivo_falha, contexto_atual,
                          provedores_alternativos=None, *, retry_safe=False, attempt=0):
        """Choose the first eligible alternative. Never dispatch a request."""
        if type(attempt) is not int or attempt < 0:
            raise ValueError("attempt must be a nonnegative integer")
        category = self.categorizar_falha(motivo_falha)
        stop = {"sucesso": False, "acao": "suspender_tarefa", "categoria": category}
        if retry_safe is not True or attempt >= self.max_retries:
            return stop
        if category not in {FailureCategory.HTTP_429, FailureCategory.HTTP_5XX,
                            FailureCategory.TIMEOUT, FailureCategory.CONNECTION_ERROR}:
            return stop
        for provider in provedores_alternativos or ():
            alias = provider.get("alias")
            if (isinstance(alias, str) and alias.strip() and provider.get("allowed") is True
                    and alias != contexto_atual.get("current") and self.pode_executar(alias)[0]):
                return {"sucesso": True, "acao": "trocar_provedor",
                        "novo_provedor": alias, "categoria": category}
        return stop
