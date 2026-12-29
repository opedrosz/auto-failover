# Contributing

Start from the latest commit. The supported surface is `failover_manager`,
`review_lab`, and `example.py`; removed legacy modules must not return
without a contract and adversarial tests.

```sh
python -B example.py
python -B -m unittest discover -s tests -v
python -m pip install .
```

For a fix, first add a regression test that fails before the change, then
fix, then document. Explain the observable result and failure mode.
Include OS and Python version. Keep tests offline, deterministic, and
synthetic; concurrency tests must use fake clocks and bounded joins, not
real sleeps. Update EN and PT-BR documentation together when behavior
changes. Never commit credentials, personal paths, runtime files, or
material you cannot license under MIT. See [SECURITY.md](SECURITY.md) for
private reports.

## Português

Comece do commit mais recente. A superfície suportada é
`failover_manager`, `review_lab` e `example.py`; módulos legados removidos
não devem voltar sem contrato e testes adversariais.

Para uma correção, primeiro acrescente regressão que falhe antes da
mudança, depois corrija e documente. Explique resultado observável e modo
de falha. Inclua SO e versão do Python. Mantenha testes offline,
determinísticos e sintéticos; concorrência com relógio falso e joins
limitados, sem sleeps reais. Atualize a documentação EN e PT-BR juntas.
Nunca commite credenciais, caminhos pessoais, arquivos de execução ou
material que não possa licenciar sob MIT. Ver [SECURITY.md](SECURITY.md)
para relatos privados.

## Packaging and versioning

Build in a dedicated environment with the backend pinned in pyproject.toml.
Run the unittest suite and examples from the source tree, then test the wheel
import from outside that tree. Run the Windows and Linux CI matrix before
releasing. Follow semantic versioning and keep changes in the Unreleased section
until a candidate is approved. The existing version metadata identifies this
development line. It does not authorize publishing a replacement artifact.
