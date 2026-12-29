# Auto Failover

[English](README.md) · [Arquitetura](ARCHITECTURE.pt-BR.md) ·
[Referência de API](API.pt-BR.md) · [Pesquisa](research/README.pt-BR.md) ·
[MIT](LICENSE)

Política experimental e offline em Python para decidir se uma tarefa pode
passar para outro provedor elegível após uma falha transitória. Ela nunca
contata provedor, despacha trabalho ou autoriza retentativa sozinha.

## Superfície suportada

- `failover_manager` — classificação de falhas, consentimento explícito de
  retentativa/custo e circuit breaker em memória com sonda half-open única.
- `review_lab` — revisão sintética de evidência AEGIS e o Desktop
  Decision-State Demonstrator (HTML estático, sem conexão live).
- `example.py` — duas decisões offline determinísticas.

Todo o restante das distribuições anteriores (orquestração, checkpoints,
controladores de segurança/parada, supervisor, memória compartilhada,
recuperação de tarefas, log de auditoria, validação de configuração) foi
**removido na 2.0.0-rc.1** porque prometia enforcement que não entregava.
Não há adapters live, launchers, tabelas de provedores nem scripts
operacionais nesta árvore.

## Experimente

Requer CPython 3.11+ no Windows ou Linux. Sem dependências de runtime.

```sh
python -B example.py
python -B -m unittest discover -s tests -v
python -B review_lab.py --case transient
```

```text
trocar_provedor beta
suspender_tarefa -
```

Ou instale o pacote:

```sh
python -m pip install .
```

## Peça uma decisão

```python
from failover_manager import FailoverManager

politica = FailoverManager()
plano = politica.executar_failover(
    "job_42", {"status": 503}, {"current": "alpha"},
    [{"alias": "beta", "allowed": True}],
    retry_safe=True, attempt=0,
)
print(plano["acao"], plano.get("novo_provedor", "-"))
```

Regras importantes:

- Use `retry_safe=True` somente após confirmar que a operação anterior
  terminou e que repetir é seguro. Valores truthy não substituem.
- Forneça apenas alternativas confiáveis e pré-aprovadas (`allowed is True`).
- Quota esgotada exige adicionalmente `cost_authorized=True`. Alternativa
  permitida **não** é autorização financeira.
- Recusa, segurança, autenticação, faturamento e cancelamento manual
  reconhecidos suspendem a tarefa mesmo com status transitório.
- Controle tentativas, rate limits e `Retry-After` na aplicação chamadora.
- Registre resultados com `registrar_falha(alias, categoria)` e
  `registrar_sucesso(alias)`. Três falhas consecutivas abrem o circuito por
  30 segundos; depois, exatamente uma sonda half-open é admitida.

O classificador de texto é heurístico e bilíngue (EN/PT-BR), com casamento
por palavras inteiras para evitar falsos bloqueios por substring. Bloqueie
recusa, segurança ou faturamento na origem, mesmo em linguagem não
reconhecida. Uma proposta não estabelece autorização, custo, idempotência
nem execução exatamente uma vez. O estado do circuito é em memória, por
instância.

## Coleção de pesquisa

[Pesquisa AEGIS e Desktop Decision-State Demonstrator](research/README.pt-BR.md):
experimental, sintética e determinística. AEGIS é laboratório de pesquisa,
não produto de segurança homologado. Sem inferência live, fontes privadas
ou adapters operacionais.

## Custódia persistente opcional

`failover_manager.effect_ledger.EffectLedger` registra uma reserva durável e
um recibo terminal verificado pela aplicação. O exemplo local
`python example_ledger.py` usa um banco descartável. Informe
`outcome_uncertain=True` para suspender decisões com efeito anterior incerto.
Alternativas marcadas com `requires_cost_authorization=True` exigem
aprovação de um `CostScope` exato. A [referência da API](API.pt-BR.md)
descreve a vinculação ao provedor, à configuração e às condições financeiras.
