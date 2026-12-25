# Auto Failover

[English](README.md) · [Arquitetura](ARCHITECTURE.md) · [MIT](LICENSE)

Biblioteca experimental em Python para decidir se uma tarefa pode passar para
outro provedor disponível após uma falha transitória. O exemplo simula a decisão
sem credenciais, modelos, configuração ou rede.

## Experimente

Na raiz de uma cópia limpa, use CPython 3.13 no Windows ou Linux.

```sh
python -B example.py
python -B -m unittest discover -s tests -v
```

O primeiro erro 503 permite sugerir o provedor alternativo. O segundo inclui
uma recusa que impede a troca.

```text
trocar_provedor beta
suspender_tarefa -
```

## Integração

```python
from failover_manager.failover_manager import FailoverManager

politica = FailoverManager()
plano = politica.executar_failover(
    "job_42", {"status": 503}, {"current": "alpha"},
    [{"alias": "beta", "allowed": True}], retry_safe=True, attempt=0,
)
print(plano["acao"])
```

Só use `retry_safe=True` após confirmar que a execução anterior terminou e que é
seguro repetir a operação. Forneça apenas alternativas autorizadas. Controle as
tentativas e respeite limites e Retry-After na aplicação. Registre cada falha
com `registrar_falha(alias, categoria)`. Após três falhas, o provedor fica de fora
por 30 segundos. Em caso de sucesso, use `resetar_provedor(alias)`.

A classificação por texto é heurística. Bloqueie previamente qualquer recusa,
risco de cobrança ou restrição de segurança. A biblioteca só recomenda uma ação.

O exemplo usa a política em memória. Os demais módulos são experimentais e usam
dados sintéticos. Os 70 cenários adaptados usam simulações de provedor, custo,
projetos e capacidades. Nove regressões adicionais cobrem decisões e o adaptador
de processos desativado. Nenhuma troca real ou preço foi homologado. Scripts de
inicialização e adaptadores externos ficaram fora desta versão.

## Coleção de pesquisa

[Pesquisa AEGIS e Desktop Community](research/README.pt-BR.md): notas bilíngues, exemplos determinísticos e regressões. Sem inferência real ou fontes privadas.
