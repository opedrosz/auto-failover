
"""An offline reservation and receipt example using a disposable database."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from failover_manager.effect_ledger import EffectLedger


def main() -> None:
    with TemporaryDirectory() as directory:
        path = Path(directory) / "effects.sqlite3"
        intent = sha256(b"example intent").hexdigest()
        ledger = EffectLedger(path)
        assert ledger.reserve("job-1", intent)

        # In an application this value comes from independent verification.
        receipt = sha256(b"synthetic receipt for the local example").hexdigest()
        reopened = EffectLedger(path)
        assert not reopened.reserve("job-1", intent)
        result = reopened.reconcile("job-1", intent, state="committed",
                                    evidence_sha256=receipt, verified=True)
        assert reopened.lookup("job-1") == result
        print(result.state)


if __name__ == "__main__":
    main()
