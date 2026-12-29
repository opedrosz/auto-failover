# Architecture

[Português](ARCHITECTURE.pt-BR.md)

The supported surface is deliberately small: an offline decision policy
(`failover_manager`), a synthetic evidence-review lab (`review_lab`), and
an example. There is no I/O, network, process control, persistence, or
provider integration. State lives inside one `FailoverManager` instance.

## Decision flow

```mermaid
flowchart TD
    A[Failure description] --> B{Blocking signal?<br/>refusal / security / auth /<br/>billing / manual cancel}
    B -- yes --> S[Suspend]
    B -- no --> C{Category}
    C -- quota --> D{retry_safe and<br/>cost_authorized and<br/>allowed alternative?}
    C -- transient 429/5xx/<br/>timeout/connection --> E{retry_safe and<br/>budget and allowed<br/>alternative?}
    C -- other / unknown --> S
    D -- no --> S
    E -- no --> S
    D -- yes --> F{Circuit breaker<br/>admits alternative?}
    E -- yes --> F
    F -- no --> S
    F -- yes --> P[Propose alternative<br/>caller decides and dispatches]
```

Classification precedence is fixed: manual cancellation, refusal,
security, expired credential, authentication, billing, quota, rate limit,
request-shape problems (context/tools/model/config), then transient
timeout/connection/5xx. Unknown or malformed input suspends. Status may
be an int or a three-digit string; bool/float statuses are rejected.
Text matching is whole-word/phrase based after accent normalization, so
blocking substrings inside other words do not trigger false suspensions.

## Circuit breaker

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Closed: failure below threshold / success resets
    Closed --> Open: threshold consecutive failures
    Open --> HalfOpen: cooldown elapsed, one probe claimed
    HalfOpen --> Closed: probe success recorded
    HalfOpen --> Open: probe failure recorded or probe timeout
```

The breaker is thread-safe within one process. After cooldown exactly
one caller claims the half-open probe; concurrent callers are refused
until the probe resolves or times out, and an abandoned probe reopens
the circuit instead of admitting more work. There is no distributed
coordination and no persistence across restarts: a restart forgets
cooldowns, which the caller must treat as uncertain, not as cleanup.

## Evidence custody in the lab

```mermaid
flowchart LR
    T[Terminal state] --> V{Transport closed and<br/>zero in flight and<br/>runtime stopped and<br/>request+generation match?}
    V -- no --> U[uncertain / blocked]
    V -- yes --> R{Replay or<br/>stale generation?}
    R -- yes --> U
    R -- no --> D[Policy decision:<br/>proposal or blocked]
```

`DecisionReviewer` consumes each request/generation once per process and
blocks older generations. Evidence is synthetic and caller-supplied; the
lab is not an authorization authority, does not supervise processes, and
its custody does not survive restart.

## Boundaries and non-guarantees

- A proposal is not authorization, dispatch, or proof of idempotence.
- Exactly-once execution is not provided.
- An allowed alternative is not cost authorization; quota switching
  requires explicit `cost_authorized=True`.
- The classifier is heuristic. Upstream systems must reject policy,
  safety, and billing blocks even when phrased unfamiliarly.
- Removed legacy modules are not supported and must not be reintroduced
  without contracts and adversarial tests.

## Optional effect ledger

The policy and review lab remain independent of the SQLite ledger. Its sole
transition is a durable reservation with uncertain outcome followed by a
caller-verified terminal receipt. Once a reservation exists, another process
cannot claim that ID. Looking up a committed record after a lost response
returns the recorded evidence digest. Digest values identify caller-held
artifacts. The ledger neither proves the external outcome nor resumes a side
effect.
