# ORION Research — AEGIS & Desktop Decision-State Demonstrator

[Português](README.pt-BR.md) · [Policy library](../README.md) ·
[Companion project](https://github.com/opedrosz/orion-resource-manager)

Offline, synthetic, deterministic research examples. No private
implementation, third-party code, operational adapters, model weights,
hardware inventory, or private logs are included. MIT covers these files.

## 1. AEGIS Research — evidence before retry (experimental)

AEGIS Research is an experimental lab, **not a homologated security
product or authorization authority**. Failure classification is not
permission to act. A transient error may justify considering another
worker only after the previous operation is confirmed stopped, replay is
explicitly safe, the candidate is pre-approved, retry budget remains --
and, for quota exhaustion, cost is explicitly authorized. An allowed
alternative alone is not financial authorization.

The lab binds synthetic evidence to request and generation. A terminal
state alone is insufficient: transport must be closed, zero operations
in flight, and runtime confirmed stopped. `DecisionReviewer` consumes
each request/generation once per process and blocks replay and stale
generations. Missing, mismatched, replayed, or stale evidence yields
`uncertain/blocked`. A caller can fabricate every boolean; custody is
in-memory and resets on restart, which is uncertainty, not cleanup. The
lab proposes; it never dispatches.

```sh
python -B review_lab.py
python -B review_lab.py --case "cancel in flight"   # exit 2
python -B -m unittest discover -s tests -v
```

| Fixture | Custody | Decision | Single-case exit |
|---|---|---|---:|
| Transient + confirmed + repeat safe + approved | confirmed | proposal | 0 |
| Runtime not stopped | uncertain | blocked | 2 |
| Cancel in flight | uncertain | blocked | 2 |
| Stale generation | uncertain | blocked | 2 |
| Refusal over transient | confirmed | blocked | 2 |
| Repeat not safe | confirmed | blocked | 2 |
| Alternative not approved | confirmed | blocked | 2 |

The batch without `--case` returns 0 when the research run completes;
each row retains its own outcome. A completed audit is not a successful
authorization.

### Research checklist

* Separate an issued cancel, an acknowledged cancel, and a verified stop.
* Tie approvals to immutable payload, purpose, scope, and expiration;
  one-time consumption and an independent authority for real systems.
* Treat loopback, declarative permissions, OS job controls, and timeouts
  as separate controls; none is a complete sandbox.
* Reject ambiguous identity, inherited credentials, and unexpected
  remote fallback. Keep sensitive information out of logs.
* Demonstrate negative cases before enabling live execution. Fail closed
  when equivalent evidence cannot be recovered after interruption.

Real inter-process authority, durable custody across restarts, native job
supervision, and security review are independent gates, none claimed here.

## 2. Desktop Decision-State Demonstrator

Formerly "Desktop Community" -- renamed because the deliverable is a
static demonstrator of decision states, not a desktop product or
community platform. Principles demonstrated: explicit `uncertain`
state; stream completion, accepted cancellation, or an old callback must
not implicitly unlock a session; a fresh request must not inherit an old
terminal; proposed is not authorized; the interface is not the sole
authority for admission.

```sh
python -B review_lab.py --html decision-review.html
```

The generated file is a static table of the seven cases: no scripts,
external resources, network requests, forms, or live connection. Data is
escaped, the content security policy is restrictive, and existing files
are never overwritten. It is **not a native desktop application, IPC
layer, or automated controller**.

## Provenance and contribution

Design concepts were informed by internal ORION research; private
implementation and evidence were not exported, and historical test
reports from other builds are not results of this repository. Add
negative fixtures with a stated invariant and deterministic reproduction.
Never attach private logs, credentials, unrelated vulnerability details,
or personal telemetry.
