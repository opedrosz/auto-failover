# ORION Research — AEGIS & Desktop Community

[Português](README.pt-BR.md) · [Policy library](../README.md) · [Companion project](https://github.com/opedrosz/orion-resource-manager)

An offline decision review lab inspired by ORION Genesis security and native-application research. The new examples contain no private implementation, third-party code, operational adapters, model weights, hardware inventory or private logs. MIT covers these files. The public Auto Failover policy remains unchanged.

## 1. AEGIS Research — evidence before retry

Failure classification is not authority to act. An HTTP transient error may justify considering a different worker only after confirmation that the previous operation stopped, replay is safe, the candidate is allowed, and retry limits permit it. A denial, uncertain transport or unconfirmed shutdown cannot be interpreted as success. Maintain a unique request identity and generation, and do not release a slot while cancellation or transport calls are outstanding. A restart is not evidence of cleanup.

The example binds *synthetic evidence* to a generation and request. A terminal alone is insufficient: the sample requires an independently supplied runtime-stopped flag, confirmed transport closure and zero in-flight operations. Missing or mismatching evidence yields uncertain/blocked. Then the existing public failover policy returns a proposal for an eligible alternate; dispatch never occurs. The example is not a real authorization authority: a caller can fabricate the booleans. It does not supervise processes or persist a distributed latch.

```sh
python -B review_lab.py
python -B -m unittest discover -s tests -v
```

| Fixture | Custody | Decision | Single-case exit |
|---|---|---|---:|
| Transient + confirmed + repeat safe + approved | confirmed | proposal | 0 |
| Runtime not stopped | uncertain | blocked | 2 |
| Cancel in flight | uncertain | blocked | 2 |
| Old generation | uncertain | blocked | 2 |
| Refusal over transient | confirmed | blocked | 2 |
| Repeat not safe | confirmed | blocked | 2 |
| Alternative not approved | confirmed | blocked | 2 |

`python -B review_lab.py --case "cancel in flight"` returns exit 2. The batch without a case returns 0 when the research run completes; each row retains its own outcome. This distinction avoids conflating a completed audit with successful authorization.

### Research checklist

* Separate an issued cancel from an acknowledged cancel and a verified stop.
* Tie approvals to immutable payload, purpose, scope and expiration; use one-time consumption and an independent authority.
* Treat loopback, declarative permissions, Windows Job Objects and timeouts as separate controls; none is a complete sandbox. Verify owned process trees, sockets, and cleanup evidence independently.
* Reject ambiguous identity, inherited credentials and unexpected remote fallback. Use minimum privileges and bound inputs. Keep sensitive information out of logs.
* Demonstrate negative cases before enabling live execution. Fail closed if equivalent evidence cannot be recovered after an interruption.

This is a defensive checklist, not a claim of platform-specific hardening. Real inter-process authority, durable custody across restarts, native job supervision and security review are independent gates.

## 2. Desktop Community — user-visible state

A community interface should represent facts rather than inferred success. Use an explicit uncertain state; do not let completion of a stream, accepted cancellation or an old callback implicitly unlock a session. A fresh request must not inherit an old terminal. Display whether an alternative is merely proposed or actually authorized. An interface must not be the sole authority for runtime admission.

The static HTML report demonstrates these distinctions without requiring a desktop framework, provider or model:

```sh
python -B review_lab.py --html decision-review.html
```

Open the generated file locally in a browser. It contains a table with seven cases, no scripts, external resources, network requests, forms or live connection. It escapes rendered data, has a restrictive content security policy and refuses to overwrite an existing output file. It is an example report, **not Renaissance Desktop, native IPC, or an automated controller**.

For a future native UI, test generation-bound callbacks, stale terminals, cancellation during submission, incomplete streams, unknown errors and concurrent calls. A trustworthy native boundary commits the authoritative state before presenting closure; a disabled button is not enforcement. The local report provides an accessible baseline for discussing this contract, not a simulation of the operating system.

### Historical provenance

December 2026 internal audits and founder-supplied logs informed this design: a simulation-only authenticated desktop session, successive fixes to terminal validation and cancellation custody, and a separate local build with 22 JS and 15 Rust tests reported passing after a syntax-only compatibility correction. Those are historical reports, not results of this repository. Native IPC, release build and live operation were not established by those reports. Selected source snapshots were reviewed for design concepts; their implementation and private evidence were not exported. The example here is independently reproducible and must not be represented as proof of AEGIS or the full Desktop.

## Contribution ideas

Add a negative fixture that exposes contradictory status/exit/evidence, describe the invariant, and show deterministic reproduction. For new UI examples, use mock state and no external resources. Never attach private logs, credentials, vulnerability details from unrelated software, or personal device telemetry.
