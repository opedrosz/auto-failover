# Auto Failover

[Português](README.pt-BR.md) · [Architecture](ARCHITECTURE.md) ·
[API reference](API.md) · [Research](research/README.md) · [MIT](LICENSE)

Experimental, offline Python policy for deciding whether a task may move
to another eligible provider after a transient failure. It never contacts
a provider, dispatches work, or authorizes a retry by itself.

## Supported surface

- `failover_manager` — failure classification, explicit retry/cost
  consent, and an in-memory circuit breaker with a single half-open probe.
- `review_lab` — synthetic AEGIS evidence review and the Desktop
  Decision-State Demonstrator (static HTML, no live connection).
- `example.py` — two deterministic offline decisions.

Everything else from earlier distributions (orchestration, checkpoints,
security/stop controllers, supervisor, shared memory, task recovery,
audit logging, config validation) was **removed in 2.0.0-rc.1** because it
promised enforcement it did not deliver. There are no live adapters,
launchers, provider tables, or operational scripts in this source tree.

## Try it

Requires CPython 3.11+ on Windows or Linux. No runtime dependencies.

```sh
python -B example.py
python -B -m unittest discover -s tests -v
python -B review_lab.py --case transient
```

```text
trocar_provedor beta
suspender_tarefa -
```

Or install the package:

```sh
python -m pip install .
```

## Ask for a decision

```python
from failover_manager import FailoverManager

policy = FailoverManager()
plan = policy.executar_failover(
    "job_42", {"status": 503}, {"current": "alpha"},
    [{"alias": "beta", "allowed": True}],
    retry_safe=True, attempt=0,
)
print(plan["acao"], plan.get("novo_provedor", "-"))
```

Rules that matter:

- Set `retry_safe=True` only after verifying the previous operation has
  ended and repeating it is safe. Truthy substitutes do not count.
- Pass only trusted, pre-approved alternatives (`allowed is True`).
- Quota exhaustion additionally requires `cost_authorized=True`. An
  allowed alternative is **not** financial authorization.
- Recognized refusal, security, authentication, billing, and manual
  cancellation signals suspend the task even with a transient status.
- Track attempts, rate limits, and `Retry-After` in the caller.
- Record outcomes with `registrar_falha(alias, category)` and
  `registrar_sucesso(alias)`. Three consecutive failures open the circuit
  for 30 seconds; afterwards exactly one half-open probe is admitted.

The text classifier is heuristic and bilingual (EN/PT-BR), with
whole-word matching to avoid substring false positives. Reject policy,
safety, or billing blocks upstream even in unfamiliar language. A
proposal cannot establish authorization, cost, idempotence, or
exactly-once execution. Circuit state is in-memory and per instance.

## Research collection

[AEGIS Research and the Desktop Decision-State Demonstrator](research/README.md):
experimental, synthetic, deterministic. AEGIS is a research lab, not a
homologated security product. No live inference, private sources, or
operational adapters are included.

## Optional persistent effect custody

Use `failover_manager.effect_ledger.EffectLedger` when the calling application
owns an effect that must survive restarts without duplicate dispatch.
`python example_ledger.py` runs a local example with a disposable database.

Use `outcome_uncertain=True` to suspend a decision before claiming a
circuit-breaker probe. Alternatives explicitly marked
`requires_cost_authorization=True` require explicit approval of an exact
`CostScope`, including the stable alternative, configuration, pricing
revision, currency and maximum cost. See [API reference](API.md) before
dispatching any paid proposal.
