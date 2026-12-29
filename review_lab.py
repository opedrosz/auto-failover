"""Offline research example: decision evidence, not a runtime or authority.

AEGIS Research (experimental) and the Desktop Decision-State
Demonstrator share this lab. Evidence is synthetic and caller-supplied:
a caller can fabricate every boolean, so a "proposal" here is never an
authorization and never dispatches work. ``DecisionReviewer`` adds
single-use custody within one process: the same request/generation
cannot be reviewed twice, and an older generation than one already seen
is stale. That custody is in-memory only; it does not survive restart
and is not a distributed latch.
"""

from __future__ import annotations

import argparse
import html
import json
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from failover_manager.failover_manager import FailoverManager


@dataclass(frozen=True)
class Evidence:
    """Synthetic closure evidence bound to one request and generation."""

    request: str
    generation: int
    terminal: str
    transport_closed: bool
    operations_in_flight: int
    runtime_stopped: bool

    def confirmed(self, request: Any, generation: Any) -> bool:
        """True only for exact identity and complete closure evidence.

        A terminal state alone is insufficient: transport must be
        closed, no operation may remain in flight, and the runtime must
        be confirmed stopped. Types are strict; ``1`` is not ``True``.
        """
        return (
            isinstance(request, str)
            and bool(request.strip())
            and type(generation) is int
            and generation > 0
            and isinstance(self.request, str)
            and type(self.generation) is int
            and (self.request, self.generation) == (request, generation)
            and self.terminal in ("completed", "cancelled", "failed")
            and self.transport_closed is True
            and type(self.operations_in_flight) is int
            and self.operations_in_flight == 0
            and self.runtime_stopped is True
        )


def _blocked(state: str, reason: str) -> dict[str, Any]:
    return {"state": state, "decision": "blocked", "exit_code": 2, "reason": reason}


class DecisionReviewer:
    """Single-use, generation-aware reviewer for one process.

    The first review of a request/generation consumes it, whatever the
    outcome; replaying the same evidence is blocked. A generation older
    than the newest seen for that request is stale and blocked. State
    is in-memory only and resets on restart, which must be treated as
    uncertain custody, never as cleanup evidence.
    """

    def __init__(self, manager: FailoverManager | None = None) -> None:
        self._manager = manager if manager is not None else FailoverManager()
        self._lock = threading.Lock()
        self._consumed: set[tuple[str, int]] = set()
        self._newest_generation: dict[str, int] = {}

    def review(
        self,
        evidence: Any,
        *,
        request: Any,
        generation: Any,
        repeat_safe: Any,
        error: Any,
        alternatives: Any,
        attempt: Any = 0,
        cost_authorized: Any = False,
        current: Any = "alpha",
    ) -> dict[str, Any]:
        if not isinstance(request, str) or not request.strip():
            return _blocked("uncertain", "invalid_request")
        if type(generation) is not int or generation <= 0:
            return _blocked("uncertain", "invalid_generation")
        if type(attempt) is not int or attempt < 0:
            return _blocked("uncertain", "invalid_attempt")

        with self._lock:
            key = (request, generation)
            if key in self._consumed:
                return _blocked("uncertain", "replay")
            newest = self._newest_generation.get(request)
            if newest is not None and generation < newest:
                return _blocked("uncertain", "stale_generation")
            self._consumed.add(key)
            if newest is None or generation > newest:
                self._newest_generation[request] = generation

        if not isinstance(evidence, Evidence) or not evidence.confirmed(request, generation):
            return _blocked("uncertain", "closure_not_confirmed")

        try:
            plan = self._manager.executar_failover(
                request,
                error,
                {"current": current},
                alternatives,
                retry_safe=repeat_safe is True,
                cost_authorized=cost_authorized is True,
                attempt=attempt,
            )
        except ValueError:
            return _blocked("uncertain", "invalid_input")
        if plan["acao"] == "trocar_provedor":
            return {
                "state": "confirmed",
                "decision": "proposal",
                "exit_code": 0,
                "alternative": plan["novo_provedor"],
                "category": plan["categoria"],
                "reason": plan["motivo"],
            }
        return {
            "state": "confirmed",
            "decision": "blocked",
            "exit_code": 2,
            "category": plan["categoria"],
            "reason": plan["motivo"],
        }


def review(evidence: Any, **kwargs: Any) -> dict[str, Any]:
    """Stateless one-shot review.

    Prefer ``DecisionReviewer`` when replay/stale protection matters;
    this convenience form has no memory between calls.
    """
    return DecisionReviewer().review(evidence, **kwargs)


def examples() -> list[dict[str, Any]]:
    """Seven deterministic synthetic cases; each uses fresh custody."""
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
    return [
        {
            "case": name,
            **DecisionReviewer().review(
                ev,
                request="sample",
                generation=1,
                repeat_safe=safe,
                error=error,
                alternatives=[{"alias": "beta", "allowed": allowed}],
            ),
        }
        for name, ev, safe, error, allowed in cases
    ]


def render(rows: list[dict[str, Any]]) -> str:
    """Self-contained static HTML report; no script, forms, or network."""
    body = "".join(
        "<tr>"
        + "".join(
            f"<td>{html.escape(str(row.get(key, '—')))}</td>"
            for key in ("case", "state", "decision", "exit_code", "alternative", "reason")
        )
        + "</tr>"
        for row in rows
    )
    return (
        "<!doctype html><html lang=\"en\"><meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<meta http-equiv=\"Content-Security-Policy\" "
        "content=\"default-src 'none'; style-src 'unsafe-inline'\">\n"
        "<title>Desktop Decision-State Demonstrator</title><style>\n"
        "body{font:1rem system-ui,sans-serif;margin:2rem auto;padding:0 1rem;"
        "max-width:56rem;color:#17212d;background:#f6f8fa}\n"
        "table{border-collapse:collapse;width:100%;background:white}"
        "th,td{text-align:left;padding:.75rem;border-bottom:1px solid #ddd}\n"
        "caption{text-align:left;margin-bottom:1rem}footer{margin-top:1rem}\n"
        "</style><h1>Desktop Decision-State Demonstrator</h1>\n"
        "<p>Synthetic evidence only / Evidência sintética. "
        "A proposal is not authorization and does not dispatch work.</p>\n"
        "<table><caption>Seven deterministic cases / "
        "Sete casos determinísticos</caption>\n"
        "<thead><tr><th>Case</th><th>Custody</th><th>Decision</th>"
        "<th>Exit</th><th>Alternative</th><th>Reason</th></tr></thead>\n"
        f"<tbody>{body}</tbody></table>"
        "<footer>No provider, model, or live Desktop connection.</footer></html>"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--html", type=Path,
        help="write a new local static report (fails if it exists)",
    )
    parser.add_argument("--case", choices=[row["case"] for row in examples()])
    args = parser.parse_args()
    rows = examples()
    if args.html:
        with args.html.open("x", encoding="utf-8") as out:
            out.write(render(rows))
    if args.case:
        row = next(row for row in rows if row["case"] == args.case)
        print(json.dumps(row))
        return int(row["exit_code"])
    print(json.dumps(rows, indent=2))
    return 0  # Batch completed; each row retains its own decision code.


if __name__ == "__main__":
    raise SystemExit(main())
