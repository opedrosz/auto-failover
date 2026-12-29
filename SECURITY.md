# Security

Supported versions: only the most recent pre-release candidate
(2.0.0-rc.1) is reviewed during this experimental phase. Older tags,
removed legacy modules, and historical distributions are unsupported.

This library performs no I/O and holds no credentials. It is a decision
policy, not a security boundary: a proposal does not authorize dispatch,
cost, or replay. Callers must enforce authorization, budgets, and
idempotence in their own systems.

Report vulnerabilities privately via **Security → Report a vulnerability**
in this repository if available; otherwise open a minimal issue asking
for a private channel, without reproduction details. Include the commit,
Python version, operating system, and a small synthetic reproducer in the
private report. Never post credentials, personal paths, runtime files, or
production traces. Revoke exposed secrets before attempting any cleanup;
rewriting history does not revoke a credential.

## Português

Versões suportadas: apenas a candidata pré-release mais recente
(2.0.0-rc.1) é revisada nesta fase experimental. Tags antigas, módulos
legados removidos e distribuições históricas não têm suporte.

Esta biblioteca não faz I/O nem guarda credenciais. É uma política de
decisão, não uma fronteira de segurança: proposta não autoriza despacho,
custo nem repetição. O chamador deve impor autorização, orçamentos e
idempotência nos próprios sistemas.

Informe vulnerabilidades em privado pela aba **Security** do repositório,
se disponível; caso contrário, abra issue mínima pedindo canal privado,
sem detalhes de reprodução. Nunca poste credenciais, caminhos pessoais,
arquivos de execução ou traces de produção. Revogue segredos expostos
antes de qualquer limpeza; reescrever histórico não revoga credencial.

Store the optional effect ledger in a dedicated local database under a trusted
application account. Keep IDs opaque and store only digests of independently
verified evidence. A timeout or interruption leaves the reservation uncertain.
The caller is responsible for the remote evidence and for enforcing cost policy
when choosing an alternative. The ledger does not contact services.

For paid alternatives, derive the offered scope from a trusted catalog and the
approved scope from the caller's authorization record. Recheck the returned
scope and quote expiry at dispatch. The library does not enforce budgets or
authenticate the approval record.

## Secret detection

See the [secret detection pipeline](tools/security/README.md) for local checks,
release gates and incident handling.

ORION-SEC-AF-001 identified a synthetic fixture in the historical
audit-log sanitization test. The test injected the value and asserted its
absence from the serialized audit log. The contemporaneous consolidation
report also identified it as synthetic. The history scan suppresses only
the fingerprint for that commit, file, rule and line. Source and
distribution scans continue to use the full ruleset.
