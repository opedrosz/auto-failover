# Changelog

## Unreleased

- Require matching stable identity, configuration and financial terms for paid alternatives.
- Verify wheel installation and installed examples in the cross-platform matrix.

- Add optional durable effect receipts with restart-safe and idempotent reconciliation.
- Suspend uncertain effects and require consent scoped to the selected paid alias.
- Refuse malformed stored receipts and keep ledger operations from creating a missing backing file.
- Pin the packaging backend and static-analysis action references.

## 2.0.0-rc.1 · Privacy containment and core hardening candidate

Breaking changes:

- Removed the nine legacy modules from the supported distribution
  (security/stop controllers, checkpoint manager, orchestrator, audit
  logger, config validator, supervisor, shared memory, task recovery)
  and the legacy scenario/fixture tests. They promised enforcement they
  did not deliver; the supported surface is now `failover_manager`,
  `review_lab`, and `example.py`.
- Quota exhaustion now requires explicit `cost_authorized=True` in
  addition to `retry_safe=True` and a pre-approved alternative. An
  allowed alternative is not financial authorization.
- New categories `recusa` (refusal) and `faturamento` (billing) are
  distinct from security/unknown. Blocking signals keep precedence over
  transient status codes.
- History sanitization candidate: operational files and personal/internal
  references were removed from the prepared history, which changes commit
  hashes. Publication of the rewritten history is a separate, explicitly
  approved operation; this changelog entry does not claim it has happened.

Improvements:

- Strict input validation; malformed context/alternatives suspend safely
  instead of raising incidental errors. HTTP status accepts int or
  three-digit string; bool/float statuses are rejected.
- Whole-word bilingual classification; substring false positives such as
  "auth" inside another word no longer block transient switches, and
  "connection refused" is a connection error, not a refusal.
- Thread-safe circuit breaker with a single half-open probe; abandoned
  probes reopen the circuit. `registrar_sucesso` closes the circuit.
- `DecisionReviewer` adds single-use request/generation custody with
  replay and stale-generation blocking (in-memory only).
- Installable package via `pyproject.toml` (Python 3.11+, no runtime
  dependencies), EN/PT-BR documentation parity, Mermaid state/custody
  diagrams, API reference, adversarial tests, measured coverage, and
  Gitleaks/CodeQL CI configuration.
- "Desktop Community" renamed to Desktop Decision-State Demonstrator.
  AEGIS Research is explicitly experimental, not a homologated product.
- SBOM regenerated for this candidate with file hashes; it describes the
  supported source files and zero runtime dependencies.

Not claimed: live provider switching, exactly-once execution, durable
custody across restarts, operational security enforcement, or adoption.

## 1.1.0-rc.1 · Experimental offline candidate

- Replaced machine-specific configuration and real provider data with
  synthetic inputs.
- Removed live adapters, launchers, operational reports, and import-time
  singletons from the then-current tree.
- Required explicit permission for a safe retry; recognized refusals took
  precedence over transient errors; circuit cooldown respected.
- Adapted 70 legacy scenarios for offline use and added nine regression
  tests. Superseded by 2.0.0-rc.1, which removes that legacy surface.

The MIT license applies to the source included in each release.
