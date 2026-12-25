# Pesquisa ORION — AEGIS e Desktop Community

[English](README.md) · [Biblioteca de política](../README.pt-BR.md) · [Projeto complementar](https://github.com/opedrosz/orion-resource-manager)

Laboratório offline de revisão de decisões inspirado pela pesquisa de segurança e aplicativo nativo do ORION Genesis. Os exemplos novos não contêm implementação privada, código de terceiros, adaptadores operacionais, pesos, inventário de hardware ou logs privados. A licença MIT abrange os arquivos. A política pública existente do Auto Failover permanece inalterada.

## 1. Pesquisa AEGIS — evidência antes da retentativa

Classificar uma falha não autoriza agir. Uma falha HTTP transitória permite considerar outro executor somente após confirmar encerramento anterior, segurança de repetição, alternativa permitida e limite de tentativas. Negativa, transporte incerto ou shutdown não confirmado não significam sucesso. Identifique cada pedido e geração; não libere a vaga com cancelamento ou transporte em voo. Reiniciar não é prova de limpeza.

O exemplo associa *evidência sintética* a pedido e geração. Terminal sozinho não basta: exige indicador de runtime encerrado fornecido independentemente, transporte fechado e zero operações em voo. Evidência ausente ou divergente produz uncertain/blocked. A política pública existente retorna apenas proposta de alternativa elegível; nenhuma execução é disparada. O chamador pode fabricar os booleanos: isto não é uma autoridade real de autorização, supervisor de processos ou latch distribuído persistente.

```sh
python -B review_lab.py
python -B -m unittest discover -s tests -v
```

| Fixture | Custódia | Decisão | Exit individual |
|---|---|---|---:|
| Transitória + encerrada + repetível + aprovada | confirmed | proposal | 0 |
| Runtime não encerrado | uncertain | blocked | 2 |
| Cancelamento em voo | uncertain | blocked | 2 |
| Geração antiga | uncertain | blocked | 2 |
| Negativa sobre transitória | confirmed | blocked | 2 |
| Repetição insegura | confirmed | blocked | 2 |
| Alternativa não aprovada | confirmed | blocked | 2 |

`python -B review_lab.py --case "cancel in flight"` retorna exit 2. O lote sem caso retorna 0 ao completar a pesquisa; cada linha guarda sua decisão. Auditoria concluída não significa autorização bem-sucedida.

### Checklist de pesquisa

* Separe cancelamento solicitado, aceito e encerramento verificado.
* Vincule aprovação a payload imutável, finalidade, escopo e expiração; consumo único e autoridade independente.
* Trate loopback, permissões declarativas, Windows Job Objects e timeout como controles distintos; nenhum é sandbox completa. Verifique árvore sob custódia, sockets e evidência de limpeza.
* Rejeite identidade ambígua, credenciais herdadas e fallback remoto inesperado. Use privilégio mínimo, entradas limitadas e logs sem informações sensíveis.
* Demonstre casos negativos antes de live. Mantenha bloqueado se a evidência equivalente não puder ser recuperada após interrupção.

É uma lista defensiva, não homologação de hardening específico. Autoridade entre processos, custódia durável após reinicializações, supervisão nativa e revisão de segurança exigem gates próprios.

## 2. Desktop Community — estado visível

Uma interface comunitária deve representar fatos, não inferências de sucesso. Use estado uncertain explícito; término de stream, aceite de cancelamento ou callback antigo não podem desbloquear implicitamente a sessão. Solicitação nova não herda terminal antigo. Diferencie proposta de alternativa de autorização real. A interface não deve ser a única autoridade de admissão.

O relatório HTML estático demonstra essas distinções sem framework de Desktop, provider ou modelo:

```sh
python -B review_lab.py --html decision-review.html
```

Abra o arquivo localmente no navegador. A tabela contém sete casos, sem scripts, recursos externos, chamadas de rede, formulários ou conexão live. Dados renderizados são escapados, existe política de segurança de conteúdo restritiva e o programa não sobrescreve arquivo existente. É um exemplo de relatório, **não Renaissance Desktop, IPC nativo ou controlador automatizado**.

Em futura UI nativa, teste callbacks vinculados à geração, terminais antigos, cancelamento durante submissão, streams incompletos, erros desconhecidos e chamadas concorrentes. A fronteira nativa precisa confirmar o commit do estado antes de apresentar encerramento; botão desabilitado não é controle de autoridade. O relatório local discute esse contrato sem simular o sistema operacional.

### Proveniência histórica

Auditorias internas e relatos fornecidos pelo fundador em dezembro de 2026 inspiraram o desenho: sessão Desktop autenticada em simulação, correções sucessivas de validação terminal e custódia de cancelamento, e build local separado com 22 testes JS e 15 Rust reportados como aprovados após correção sintática de compatibilidade. São relatos históricos, não resultados deste repositório. IPC nativo, release e operação real não foram comprovados por aqueles relatos. Snapshots selecionados foram consultados para conceitos; implementação e evidências privadas não foram exportadas. Este exemplo é reproduzível de forma independente e não comprova AEGIS ou Desktop integral.

## Contribuição

Acrescente fixture negativa que exponha contradição entre status, exit e evidência, declare invariante e reproduza de forma determinística. Para UI, use estado mock sem recursos externos. Nunca anexe logs privados, credenciais, detalhes de vulnerabilidades de sistemas alheios ou telemetria pessoal.
