"""Offline research example: decision evidence, not a runtime or authorization system."""
import argparse
import html
import json
from dataclasses import dataclass
from pathlib import Path

from failover_manager.failover_manager import FailoverManager


@dataclass(frozen=True)
class Evidence:
    request: str
    generation: int
    terminal: str
    transport_closed: bool
    operations_in_flight: int
    runtime_stopped: bool

    def confirmed(self, request, generation):
        return (type(generation) is int and generation > 0
                and type(self.generation) is int
                and (self.request, self.generation) == (request, generation)
                and self.terminal in ("completed", "cancelled", "failed")
                and self.transport_closed is True
                and type(self.operations_in_flight) is int
                and self.operations_in_flight == 0
                and self.runtime_stopped is True)


def review(evidence, *, request, generation, repeat_safe, error, alternatives, attempt=0):
    """Return a presentation state. Never perform a retry or accept a real grant."""
    if evidence is None or not evidence.confirmed(request, generation):
        return {"state": "uncertain", "decision": "blocked", "exit_code": 2}
    plan = FailoverManager().executar_failover(
        request, error, {"current": "alpha"}, alternatives,
        retry_safe=repeat_safe is True, attempt=attempt,
    )
    if plan["acao"] == "trocar_provedor":
        return {"state": "confirmed", "decision": "proposal", "exit_code": 0,
                "alternative": plan["novo_provedor"]}
    return {"state": "confirmed", "decision": "blocked", "exit_code": 2}


def examples():
    from dataclasses import replace
    valid = Evidence("sample", 1, "failed", True, 0, True)
    cases = [
        ("transient", valid, True, {"status": 503}, True),
        ("runtime not stopped", replace(valid, runtime_stopped=False), True, {"status": 503}, True),
        ("cancel in flight", replace(valid, operations_in_flight=1), True, {"status": 503}, True),
        ("stale generation", replace(valid, generation=2), True, {"status": 503}, True),
        ("refusal", valid, True, {"status": 503, "message": "policy refusal"}, True),
        ("not repeat safe", valid, False, {"status": 503}, True),
        ("not approved", valid, True, {"status": 503}, False),
    ]
    return [{"case": name, **review(ev, request="sample", generation=1, repeat_safe=safe,
                                     error=error, alternatives=[{"alias": "beta", "allowed": allowed}])}
            for name, ev, safe, error, allowed in cases]


def render(rows):
    """Self-contained static HTML report; no script, CDN, forms, or external calls."""
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(row.get(key, '—')))}</td>"
                                     for key in ("case", "state", "decision", "exit_code", "alternative"))
                   + "</tr>" for row in rows)
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Offline decision review</title><style>
body{font:1rem system-ui,sans-serif;margin:2rem auto;padding:0 1rem;max-width:52rem;color:#17212d;background:#f6f8fa}
table{border-collapse:collapse;width:100%;background:white}th,td{text-align:left;padding:.75rem;border-bottom:1px solid #ddd}
caption{text-align:left;margin-bottom:1rem}footer{margin-top:1rem}
</style><h1>Offline decision review</h1>
<p>Synthetic evidence only / Evidência sintética. A proposal does not dispatch work.</p>
<table><caption>Seven deterministic cases / Sete casos determinísticos</caption>
<thead><tr><th>Case</th><th>Custody</th><th>Decision</th><th>Exit</th><th>Alternative</th></tr></thead>
<tbody>""" + body + """</tbody></table><footer>No provider, model, or live Desktop connection.</footer></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, help="write a new local static report (fails if exists)")
    parser.add_argument("--case", choices=[row["case"] for row in examples()])
    args = parser.parse_args()
    rows = examples()
    if args.html:
        with args.html.open("x", encoding="utf-8") as out:
            out.write(render(rows))
    if args.case:
        row = next(row for row in rows if row["case"] == args.case)
        print(json.dumps(row))
        return row["exit_code"]
    print(json.dumps(rows, indent=2))
    return 0  # Research batch completed; individual decisions have their own codes.


if __name__ == "__main__":
    raise SystemExit(main())
