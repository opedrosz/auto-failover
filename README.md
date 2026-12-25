# Auto Failover

[Português](README.pt-BR.md) · [Architecture](ARCHITECTURE.md) · [MIT](LICENSE)

Experimental Python decision logic for switching between eligible workers
after transient failures. Simulate a plan without contacting a provider.
The example uses no account, model, configuration file or network.

## Try it

Run from a clean checkout with standard CPython 3.13 on Windows or Linux.

```sh
python -B example.py
python -B -m unittest discover -s tests -v
```

The first result proposes the eligible alternative after a 503. The second
suspends the task because a refusal takes precedence over a transient status.

```text
trocar_provedor beta
suspender_tarefa -
```

## Ask for a decision

```python
from failover_manager.failover_manager import FailoverManager

policy = FailoverManager()
plan = policy.executar_failover(
    "job_42", {"status": 503}, {"current": "alpha"},
    [{"alias": "beta", "allowed": True}], retry_safe=True, attempt=0,
)
print(plan["acao"])
```

Only set `retry_safe=True` after verifying that the previous operation has ended
and repeating it is safe. Pass only trusted, pre-approved alternatives. Track the
attempt count outside the policy and honor rate limits and Retry-After yourself.
Use `registrar_falha(alias, category)` to record failures. Three consecutive failures
exclude an alternative for 30 seconds. Call `resetar_provedor(alias)` after success.

The classifier is heuristic. Reject any policy, safety or billing block upstream
even if expressed in unfamiliar language. A recommendation cannot establish
authorization, cost or idempotence. The code never sends a request.

## Scope

The supported example uses the in-memory policy module. Related modules show
experimental checkpoints, validation and orchestration with synthetic inputs.
The 70 adapted legacy scenarios include test doubles for provider, project,
capability and price checks. Nine additional tests cover decisions and the disabled
process adapter. No live switch, external supervision or price was validated.
The older launch scripts and live adapters are outside this source release.

## Research collection

[AEGIS Research and Desktop Community](research/README.md): bilingual research notes, deterministic examples and regression tests. No live inference or private sources.
