# API reference

[Português](API.pt-BR.md)

## `failover_manager.FailoverManager`

```python
FailoverManager(
    clock=time.monotonic,          # monotonic seconds; injectable
    max_retries=6,                 # attempt budget; attempt >= this suspends
    circuit_breaker_threshold=3,   # consecutive failures to open
    cooldown_period=30.0,          # seconds open before half-open probe
    half_open_probe_timeout=30.0,  # unresolved probe reopens the circuit
)
```

Invalid constructor arguments raise `ValueError`. A legacy positional
`base_dir` argument is accepted and ignored.

### `categorizar_falha(erro_info) -> str`

Accepts a mapping (`status`/`code`/`message`/`type`), an exception, or a
string. Returns one of the `FailureCategory` values: `quota_excedida`,
`http_429`, `http_5xx`, `timeout`, `conexao_errada`,
`contexto_excedido`, `falha_autenticacao`, `credencial_expirada`,
`modelo_indisponivel`, `modelo_incompativel`,
`ferramentas_incompatibilidade`, `falha_configuracao`,
`falha_seguranca`, `recusa`, `faturamento`, `interrupcao_manual`,
`nao_classificada`. Malformed input returns `nao_classificada`.
Blocking signals beat transient status codes; see
[Architecture](ARCHITECTURE.md) for precedence.

### `executar_failover(task_id, motivo_falha, contexto_atual, provedores_alternativos=None, *, retry_safe=False, cost_authorized=False, cost_authorized_for=None, attempt=0, outcome_uncertain=False, cost_authorized_scope=None) -> dict`

Returns a proposal:

```python
{"sucesso": True, "acao": "trocar_provedor", "novo_provedor": "beta",
 "categoria": "http_5xx", "motivo": "alternativa_elegivel"}
```

or a suspension:

```python
{"sucesso": False, "acao": "suspender_tarefa",
 "categoria": "quota_excedida", "motivo": "autorizacao_de_custo_necessaria"}
```

Suspension reasons: `retry_nao_autorizado`,
`orcamento_de_tentativas_esgotado`, `autorizacao_de_custo_necessaria`,
`categoria_nao_transitoria`, `alternativas_invalidas`,
`sem_alternativa_elegivel`. A proposal requires `retry_safe is True`, a
transient category (or quota with `cost_authorized is True`), and an
alternative with `allowed is True` different from
`contexto_atual["current"]` that passes the circuit breaker. Malformed
context/alternatives suspend; malformed `task_id`/`attempt` raises
`ValueError`. Nothing is dispatched.

### Circuit breaker

- `registrar_falha(alias, categoria=None) -> dict` — count a failure;
  opens at the threshold; failure during a probe reopens.
- `registrar_sucesso(alias)` — close and clear history.
- `resetar_provedor(alias)` — same as recording success.
- `pode_executar(alias) -> (bool, str)` — reasons: `ok`,
  `half_open_probe`, `half_open_probe_em_andamento`,
  `circuit_breaker_ativo`, `alias_invalido`. Claiming the half-open
  probe is bookkeeping, not dispatch proof.

## `review_lab`

- `Evidence(request, generation, terminal, transport_closed,
  operations_in_flight, runtime_stopped)` — frozen dataclass;
  `confirmed(request, generation)` requires exact identity, a terminal
  in `completed|cancelled|failed`, closed transport, zero in flight, and
  stopped runtime, with strict types.
- `DecisionReviewer(manager=None).review(evidence, *, request,
  generation, repeat_safe, error, alternatives, attempt=0,
  cost_authorized=False, current="alpha") -> dict` — single-use per
  request/generation within the process; replay and stale generations
  return `uncertain/blocked` with reason `replay`/`stale_generation`.
  Proposals return `confirmed/proposal`, exit code 0; blocks exit 2.
- `review(evidence, **kwargs)` — stateless one-shot form; no replay
  memory between calls.
- `examples()`, `render(rows)`, and the CLI (`--case`, `--html`) produce
  the seven deterministic synthetic cases and the static Desktop
  Decision-State Demonstrator report. The HTML report escapes data, has
  a restrictive CSP, no scripts/forms/network, and refuses to overwrite.

Evidence is synthetic and caller-fabricable. The lab never authorizes or
dispatches work, and custody resets on restart.

## Effect ledger

`EffectLedger(path)` opens a dedicated database. Call
`reserve(operation_id, intent_sha256)` before dispatch. Only the first call
returns True. Use `lookup(operation_id)` after restart. An uncertain record
blocks another reservation. After external verification, call
`reconcile(operation_id, intent_sha256, state="committed", evidence_sha256=...,
verified=True)`. The other terminal value is `no_effect`. Identical receipts
are safe to record repeatedly. Neither terminal state releases the original ID
for replay. A genuinely new execution needs a new ID and fresh caller approval.

`executar_failover` accepts `outcome_uncertain` as a keyword. Any value other
than literal False suspends planning before circuit state changes. Empty
alternatives still suspend. Declare potentially paid alternatives with
`requires_cost_authorization=True` and a `cost_scope` from the trusted
catalog. Supply literal `cost_authorized=True` and the independently approved
`cost_authorized_scope`. The old alias-only approval is insufficient for paid
alternatives. The legacy boolean and optional alias still apply to unmarked
alternatives on quota failures.

```python
from failover_manager import CostScope

scope = CostScope("paid-backup", "provider-b", "configuration-2",
                  "quote-7", "USD", 125)
```

The six fields are the alias, stable alternative ID, configuration revision,
pricing revision, currency code and maximum cost in minor units. The catalog
must change the relevant revision whenever terms, configuration or provider
identity change. The application must verify expiry and the exact returned
`cost_scope` again before any dispatch. The proposal returns that scope as a
plain mapping for comparison and audit. It does not reserve a budget, verify
consent or direct a provider call.

Use a local filesystem and preserve the database under the same custody as
external receipts. An active ledger instance fails if the file disappears.
Restoring an older database can lose reservations. Before resuming after
storage loss, independently reconcile the effects that could have occurred.
