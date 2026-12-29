# Referência de API

[English](API.md)

## `failover_manager.FailoverManager`

```python
FailoverManager(
    clock=time.monotonic,          # segundos monotônicos; injetável
    max_retries=6,                 # orçamento; attempt >= isto suspende
    circuit_breaker_threshold=3,   # falhas consecutivas para abrir
    cooldown_period=30.0,          # segundos aberto antes da sonda
    half_open_probe_timeout=30.0,  # sonda sem resolução reabre o circuito
)
```

Argumentos inválidos levantam `ValueError`. Um `base_dir` posicional
legado é aceito e ignorado.

### `categorizar_falha(erro_info) -> str`

Aceita mapping (`status`/`code`/`message`/`type`), exceção ou string.
Retorna um valor de `FailureCategory`: `quota_excedida`, `http_429`,
`http_5xx`, `timeout`, `conexao_errada`, `contexto_excedido`,
`falha_autenticacao`, `credencial_expirada`, `modelo_indisponivel`,
`modelo_incompativel`, `ferramentas_incompatibilidade`,
`falha_configuracao`, `falha_seguranca`, `recusa`, `faturamento`,
`interrupcao_manual`, `nao_classificada`. Entrada malformada retorna
`nao_classificada`. Sinais de bloqueio vencem status transitório; ver
[Arquitetura](ARCHITECTURE.pt-BR.md) para a precedência.

### `executar_failover(task_id, motivo_falha, contexto_atual, provedores_alternativos=None, *, retry_safe=False, cost_authorized=False, cost_authorized_for=None, attempt=0, outcome_uncertain=False, cost_authorized_scope=None) -> dict`

Retorna uma proposta:

```python
{"sucesso": True, "acao": "trocar_provedor", "novo_provedor": "beta",
 "categoria": "http_5xx", "motivo": "alternativa_elegivel"}
```

ou uma suspensão:

```python
{"sucesso": False, "acao": "suspender_tarefa",
 "categoria": "quota_excedida", "motivo": "autorizacao_de_custo_necessaria"}
```

Motivos de suspensão: `retry_nao_autorizado`,
`orcamento_de_tentativas_esgotado`, `autorizacao_de_custo_necessaria`,
`categoria_nao_transitoria`, `alternativas_invalidas`,
`sem_alternativa_elegivel`. Proposta exige `retry_safe is True`, categoria
transitória (ou quota com `cost_authorized is True`) e alternativa com
`allowed is True`, diferente de `contexto_atual["current"]`, aprovada no
circuit breaker. Alternativas malformadas suspendem;
`task_id`/`attempt` malformados levantam `ValueError`. Nada é despachado.

Declare na alternativa paga o `cost_scope` do catálogo. A aprovação exige
`cost_authorized=True` e um `cost_authorized_scope` independente e idêntico.
`CostScope` registra alias, ID estável, revisão da configuração, revisão da
cotação, moeda e teto em unidades menores. O chamador precisa conferir
vigência e o escopo devolvido antes do despacho. Em falhas de quota, o
booleano e o alias opcionais preservam a política histórica para alternativas
sem marcação de custo. `outcome_uncertain=True` suspende antes da sonda.

### Circuit breaker

- `registrar_falha(alias, categoria=None) -> dict` — conta uma falha;
  abre no limiar; falha durante a sonda reabre.
- `registrar_sucesso(alias)` — fecha e limpa o histórico.
- `resetar_provedor(alias)` — equivalente a registrar sucesso.
- `pode_executar(alias) -> (bool, str)` — motivos: `ok`,
  `half_open_probe`, `half_open_probe_em_andamento`,
  `circuit_breaker_ativo`, `alias_invalido`. Reivindicar a sonda é
  contabilidade, não prova de despacho.

## `review_lab`

- `Evidence(request, generation, terminal, transport_closed,
  operations_in_flight, runtime_stopped)` — dataclass congelada;
  `confirmed(request, generation)` exige identidade exata, terminal em
  `completed|cancelled|failed`, transporte fechado, zero em voo e runtime
  parado, com tipos estritos.
- `DecisionReviewer(manager=None).review(evidence, *, request,
  generation, repeat_safe, error, alternatives, attempt=0,
  cost_authorized=False, current="alpha") -> dict` — uso único por
  request/generation no processo; replay e generation antiga retornam
  `uncertain/blocked` com motivo `replay`/`stale_generation`. Propostas
  retornam `confirmed/proposal`, exit 0; bloqueios, exit 2.
- `review(evidence, **kwargs)` — forma stateless de uma chamada; sem
  memória de replay entre chamadas.
- `examples()`, `render(rows)` e a CLI (`--case`, `--html`) produzem os
  sete casos sintéticos determinísticos e o relatório estático do Desktop
  Decision-State Demonstrator. O HTML escapa dados, tem CSP restritiva,
  sem scripts/formulários/rede, e recusa sobrescrever arquivo.

A evidência é sintética e fabricável pelo chamador. O laboratório nunca
autoriza nem despacha trabalho, e a custódia reinicia com o processo.

## Ledger de efeitos opcional

`EffectLedger` mantém a reserva após reinício e permite consultar o recibo
terminal com `lookup`. Preserve o banco local junto das provas externas.
Uma restauração anterior à reserva exige reconciliar os efeitos que podem
ter ocorrido antes de voltar a aceitar despachos.
