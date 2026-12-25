# Architecture

The public entry point is `failover_manager/failover_manager.py`. It uses only
the standard library and keeps state inside one manager instance. Use one
instance per sequential decision loop. There is no distributed coordination.

| Input | Behavior |
| --- | --- |
| Unknown outcome, missing retry permission or attempt ≥ 6 | Suspend |
| Recognized refusal, cancellation, security or authentication failure | Suspend |
| Recognized timeout, connection loss, 429 or 5xx | Consider an explicitly allowed alternative |
| No eligible alternative or every alternative in cooldown | Suspend |

The caller supplies a normalized error and the current alias. The classifier
recognizes a limited set of strings. Treat ambiguous input as a reason to stop
before calling the library. No endpoint is discovered. The first admitted
alternative wins in input order. Circuit timing uses a monotonic clock.
The caller owns retry budgets, cooldown across restarts, price verification,
privacy controls and reconciliation before replay.

## Data boundary

The policy performs no I/O. The legacy examples can write JSON, checkpoints,
event history or task context. Use only synthetic data, trusted identifiers
without path separators and a new private scratch directory. Pass it explicitly
as `base_dir` or set `AUTO_FAILOVER_BASE`. The fallback is `.auto-failover`
relative to the current directory. Never use these examples to process
untrusted paths, commands or production secrets. The validator is illustrative.
The supervisor has no process factory by default. Its tests inject a mock.
The test fixtures are deliberately isolated in `tests/fixtures.py`.

## Migration and rollback

This candidate narrows the old distribution to an offline example. It has no
live adapter, project inventory, real provider table, launcher or automatic
migration. Use a separate checkout. Do not reuse prior runtime directories.
Test both documented commands before promotion. If a regression occurs, halt
use of the candidate, preserve the private scratch directory when needed and
restore a known reviewed build. Reverting a privacy fix could expose old content.

Em português, a aplicação deve confirmar que a execução terminou antes de
autorizar uma nova tentativa. Diretórios de teste devem ser isolados e conter
apenas dados fictícios. A decisão em memória não envia nada pela rede.
