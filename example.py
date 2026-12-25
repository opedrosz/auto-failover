"""Two offline decisions. No provider or credentials required."""
from failover_manager.failover_manager import FailoverManager

manager = FailoverManager()
candidates = [{"alias": "beta", "allowed": True}]
for error in ({"status": 503}, {"status": 503, "message": "policy refusal"}):
    plan = manager.executar_failover("sample", error, {"current": "alpha"},
                                     candidates, retry_safe=True)
    print(plan["acao"], plan.get("novo_provedor", "-"))
