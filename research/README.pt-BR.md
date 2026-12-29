# Pesquisa ORION — AEGIS e Desktop Decision-State Demonstrator

[English](README.md) · [Biblioteca de política](../README.pt-BR.md) ·
[Projeto complementar](https://github.com/opedrosz/orion-resource-manager)

Exemplos de pesquisa offline, sintéticos e determinísticos. Sem
implementação privada, código de terceiros, adapters operacionais, pesos
de modelo, inventário de hardware ou logs privados. MIT abrange os arquivos.

## 1. Pesquisa AEGIS — evidência antes da retentativa (experimental)

AEGIS Research é um laboratório experimental, **não um produto de
segurança homologado nem autoridade de autorização**. Classificar uma
falha não é permissão para agir. Uma falha transitória só permite
considerar outro executor após encerramento anterior confirmado,
repetição explicitamente segura, candidato pré-aprovado e orçamento de
tentativas -- e, para quota esgotada, custo explicitamente autorizado.
Alternativa permitida, sozinha, não é autorização financeira.

O laboratório vincula evidência sintética a request e generation. Estado
terminal sozinho não basta: transporte fechado, zero operações em voo e
runtime confirmado parado. `DecisionReviewer` consome cada
request/generation uma vez por processo e bloqueia replay e generations
antigas. Evidência ausente, divergente, repetida ou antiga produz
`uncertain/blocked`. O chamador pode fabricar todos os booleanos; a
custódia é em memória e reinicia com o processo, o que é incerteza, não
limpeza. O laboratório propõe; nunca despacha.

```sh
python -B review_lab.py
python -B review_lab.py --case "cancel in flight"   # exit 2
python -B -m unittest discover -s tests -v
```

| Fixture | Custódia | Decisão | Exit individual |
|---|---|---|---:|
| Transitória + confirmada + repetível + aprovada | confirmed | proposal | 0 |
| Runtime não parado | uncertain | blocked | 2 |
| Cancelamento em voo | uncertain | blocked | 2 |
| Generation antiga | uncertain | blocked | 2 |
| Recusa sobre transitória | confirmed | blocked | 2 |
| Repetição insegura | confirmed | blocked | 2 |
| Alternativa não aprovada | confirmed | blocked | 2 |

O lote sem `--case` retorna 0 ao completar a pesquisa; cada linha guarda
sua decisão. Auditoria concluída não é autorização bem-sucedida.

### Checklist de pesquisa

* Separe cancelamento solicitado, aceito e encerramento verificado.
* Vincule aprovações a payload imutável, finalidade, escopo e expiração;
  consumo único e autoridade independente em sistemas reais.
* Trate loopback, permissões declarativas, controles de job do SO e
  timeouts como controles distintos; nenhum é sandbox completa.
* Rejeite identidade ambígua, credenciais herdadas e fallback remoto
  inesperado. Mantenha informações sensíveis fora de logs.
* Demonstre casos negativos antes de execução live. Mantenha bloqueado
  quando evidência equivalente não puder ser recuperada após interrupção.

Autoridade real entre processos, custódia durável após reinicialização,
supervisão nativa e revisão de segurança são gates independentes, nenhum
alegado aqui.

## 2. Desktop Decision-State Demonstrator

Antes chamado "Desktop Community" -- renomeado porque a entrega é um
demonstrador estático de estados de decisão, não um produto desktop nem
plataforma comunitária. Princípios demonstrados: estado `uncertain`
explícito; fim de stream, cancelamento aceito ou callback antigo não
desbloqueiam sessão implicitamente; request novo não herda terminal
antigo; proposto não é autorizado; a interface não é a única autoridade
de admissão.

```sh
python -B review_lab.py --html decision-review.html
```

O arquivo gerado é uma tabela estática dos sete casos: sem scripts,
recursos externos, rede, formulários ou conexão live. Dados são escapados,
a política de segurança de conteúdo é restritiva e arquivos existentes
nunca são sobrescritos. **Não é aplicativo desktop nativo, camada IPC nem
controlador automatizado.**

## Proveniência e contribuição

Conceitos de desenho foram informados pela pesquisa interna ORION;
implementação e evidências privadas não foram exportadas, e relatos
históricos de testes de outros builds não são resultados deste
repositório. Acrescente fixtures negativas com invariante declarada e
reprodução determinística. Nunca anexe logs privados, credenciais,
detalhes de vulnerabilidades alheias ou telemetria pessoal.
