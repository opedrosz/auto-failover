# Changelog

## 1.1.0-rc.1 · Experimental offline candidate

- Replaced machine-specific configuration and real provider data with synthetic inputs.
- Removed live adapters, launchers, operational reports and import-time singletons.
- Require explicit permission for a safe retry. Stop on recognized refusal signals
  before considering a transient error. Respect the circuit cooldown.
- Disabled process creation by default. Test doubles exercise the supervisor.
- Adapted 70 scenarios for offline use and added nine regression tests.

This is a breaking change to the previous distribution. The MIT license applies
to the source included here. Historical files require separate review.
