# Arquitetura

[English](ARCHITECTURE.md)

A superfície suportada é deliberadamente pequena: uma política offline de
decisão (`failover_manager`), um laboratório sintético de revisão de
evidência (`review_lab`) e um exemplo. Não há I/O, rede, controle de
processos, persistência nem integração com provedores. O estado vive em
uma instância de `FailoverManager`.

## Fluxo de decisão

```mermaid
flowchart TD
    A[Descrição da falha] --> B{Sinal de bloqueio?<br/>recusa / segurança / auth /<br/>faturamento / cancelamento}
    B -- sim --> S[Suspender]
    B -- não --> C{Categoria}
    C -- quota --> D{retry_safe e<br/>cost_authorized e<br/>alternativa permitida?}
    C -- transitória 429/5xx/<br/>timeout/conexão --> E{retry_safe e<br/>orçamento e alternativa<br/>permitida?}
    C -- outra / desconhecida --> S
    D -- não --> S
    E -- não --> S
    D -- sim --> F{Circuit breaker<br/>admite a alternativa?}
    E -- sim --> F
    F -- não --> S
    F -- sim --> P[Propor alternativa<br/>chamador decide e despacha]
```

A precedência de classificação é fixa: cancelamento manual, recusa,
segurança, credencial expirada, autenticação, faturamento, quota, rate
limit, problemas de formato (contexto/ferramentas/modelo/configuração) e
então timeout/conexão/5xx transitórios. Entrada desconhecida ou malformada
suspende. Status pode ser int ou string de três dígitos; bool/float são
rejeitados. O casamento de texto é por palavras/frases inteiras após
normalização de acentos, sem falsos bloqueios por substring.

## Circuit breaker

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Closed: falha abaixo do limiar / sucesso reseta
    Closed --> Open: falhas consecutivas no limiar
    Open --> HalfOpen: cooldown vencido, uma sonda reivindicada
    HalfOpen --> Closed: sucesso da sonda registrado
    HalfOpen --> Open: falha da sonda ou timeout da sonda
```

O breaker é thread-safe dentro de um processo. Após o cooldown,
exatamente um chamador reivindica a sonda half-open; os demais são
recusados até a sonda resolver ou expirar, e sonda abandonada reabre o
circuito em vez de admitir mais trabalho. Não há coordenação distribuída
nem persistência entre reinicializações: reiniciar esquece cooldowns, o
que deve ser tratado como incerteza, não como limpeza.

## Custódia de evidência no laboratório

```mermaid
flowchart LR
    T[Estado terminal] --> V{Transporte fechado e<br/>zero em voo e<br/>runtime parado e<br/>request+generation conferem?}
    V -- não --> U[uncertain / blocked]
    V -- sim --> R{Replay ou<br/>generation antiga?}
    R -- sim --> U
    R -- não --> D[Decisão da política:<br/>proposal ou blocked]
```

`DecisionReviewer` consome cada request/generation uma vez por processo e
bloqueia gerações mais antigas. A evidência é sintética e fornecida pelo
chamador; o laboratório não é autoridade de autorização, não supervisiona
processos e sua custódia não sobrevive a reinicialização.

## Limites e não-garantias

- Proposta não é autorização, despacho nem prova de idempotência.
- Execução exatamente uma vez não é fornecida.
- Alternativa permitida não é autorização de custo; troca por quota exige
  `cost_authorized=True` explícito.
- O classificador é heurístico. Sistemas de origem devem bloquear recusa,
  segurança e faturamento mesmo em linguagem não reconhecida.
- Módulos legados removidos não são suportados e não devem voltar sem
  contratos e testes adversariais.
