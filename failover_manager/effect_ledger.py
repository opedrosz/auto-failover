
"""Optional durable receipts for effects dispatched by a trusted caller."""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

FinalState = Literal["committed", "no_effect"]
_APPLICATION_ID = 0x41464C47
_SCHEMA = """CREATE TABLE operations (
    operation_id TEXT PRIMARY KEY NOT NULL,
    intent_sha256 TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('uncertain', 'committed', 'no_effect')),
    evidence_sha256 TEXT,
    CHECK ((state = 'uncertain') = (evidence_sha256 IS NULL))
)"""


@dataclass(frozen=True)
class EffectRecord:
    operation_id: str
    intent_sha256: str
    state: Literal["uncertain", "committed", "no_effect"]
    evidence_sha256: str | None


def _operation_id(value: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        raise ValueError("use an opaque operation identifier")


def _digest(value: object) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("expected a lowercase SHA-256 digest")


class EffectLedger:
    """Reserve once before dispatch; reconcile using independently verified evidence.

    The database is a dedicated local file managed by a trusted application.
    Receipt hashes are references to caller-owned evidence. The library does
    not validate remote outcomes and does not dispatch or retry operations.
    """

    def __init__(self, path: str | Path):
        if str(path) in ("", ":memory:"):
            raise ValueError("use a persistent dedicated local file")
        self.path = Path(path).resolve()
        with self._connection(initialize=True):
            pass

    @contextmanager
    def _connection(self, *, initialize: bool = False, read_only: bool = False):
        mode = "rwc" if initialize else "rw"
        with closing(sqlite3.connect(
            f"{self.path.as_uri()}?mode={mode}", uri=True, timeout=5, isolation_level=None
        )) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN" if read_only else "BEGIN IMMEDIATE")
            app = db.execute("PRAGMA application_id").fetchone()[0]
            revision = db.execute("PRAGMA user_version").fetchone()[0]
            objects = db.execute(
                "SELECT type, name, sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*'"
            ).fetchall()
            if initialize and not objects and app == revision == 0:
                db.execute(_SCHEMA)
                db.execute(f"PRAGMA application_id={_APPLICATION_ID}")
                db.execute("PRAGMA user_version=1")
            elif (app, revision, objects) != (
                _APPLICATION_ID, 1, [("table", "operations", _SCHEMA)]
            ):
                raise ValueError("use a dedicated compatible effect ledger file")
            if initialize and db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("effect ledger integrity check failed")
            yield db
            db.commit()

    @staticmethod
    def _get(db: sqlite3.Connection, operation_id: str) -> EffectRecord | None:
        row = db.execute(
            "SELECT operation_id, intent_sha256, state, evidence_sha256"
            " FROM operations WHERE operation_id=?", (operation_id,)
        ).fetchone()
        if row is None:
            return None
        record = EffectRecord(*row)
        _digest(record.intent_sha256)
        if record.state == "uncertain" and record.evidence_sha256 is None:
            return record
        if record.state not in ("committed", "no_effect"):
            raise ValueError("invalid effect ledger state")
        _digest(record.evidence_sha256)
        return record

    def lookup(self, operation_id: str) -> EffectRecord | None:
        _operation_id(operation_id)
        with self._connection(read_only=True) as db:
            return self._get(db, operation_id)

    def reserve(self, operation_id: str, intent_sha256: str) -> bool:
        """Return True only for the first durable reservation of this ID."""
        _operation_id(operation_id)
        _digest(intent_sha256)
        with self._connection() as db:
            current = self._get(db, operation_id)
            if current:
                if current.intent_sha256 != intent_sha256:
                    raise ValueError("operation ID is already bound to a different intent")
                return False
            db.execute("INSERT INTO operations VALUES (?, ?, 'uncertain', NULL)",
                       (operation_id, intent_sha256))
            return True

    def reconcile(
        self, operation_id: str, intent_sha256: str, *,
        state: FinalState, evidence_sha256: str, verified: bool,
    ) -> EffectRecord:
        """Record one independently verified outcome; identical repeats are harmless."""
        _operation_id(operation_id)
        _digest(intent_sha256)
        _digest(evidence_sha256)
        if verified is not True or state not in ("committed", "no_effect"):
            raise ValueError("independently verified terminal evidence is required")
        result = EffectRecord(operation_id, intent_sha256, state, evidence_sha256)
        with self._connection() as db:
            current = self._get(db, operation_id)
            if current is None or current.intent_sha256 != intent_sha256:
                raise ValueError("reservation does not match this intent")
            if current == result:
                return current
            if current.state != "uncertain":
                raise ValueError("terminal outcome already recorded")
            db.execute("UPDATE operations SET state=?, evidence_sha256=? WHERE operation_id=?",
                       (state, evidence_sha256, operation_id))
            return result
