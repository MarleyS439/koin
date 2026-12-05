# Koin

Aplicação de gestão financeira pessoal para **KDE Plasma** (Qt6 / Kirigami / PySide6), com suporte ao formato nativo `.kbackup.json` e importação/exportação compatível com backups do **Oinkoin** (`*_obackup.json`).

## Funcionalidades
- **Lançamentos & Carteiras:** despesas, receitas, transferências entre contas, edição completa, etiquetas (`#`), descrição, classificação `Fixo` / `Variável` e colagem rápida via CSV.
- **Agendamentos & Orçamentos:** compromissos recorrentes (com conclusão manual ou efetivação), calendário financeiro mensal com resumo diário e tetos de orçamento por categoria.
- **Previsões & Investimentos:** fluxo de caixa projetado (EWMA + sazonalidade semanal + agendamentos nos cenários P10/P50/P90) e simulador de juros compostos com inflação.
- **Inteligência & Relatórios:** detecção de anomalias por categoria, dicas de otimização sobre gastos variáveis, análise local via **Ollama** e exportação para **CSV**, **Planilha (.xlsx)** e **PDF analítico**.
- **Integração KDE Plasma:** ícone Breeze, notificações com som (manhã, tarde, noite e vencimentos), backup automático configurável e suporte opcional à bandeja do sistema (*tray*).

- **Proteção dos dados:** gravação atômica (sem arquivo corrompido em queda de energia), permissões 700/600, cópia de segurança automática antes de importar backups ou CSV, rotação dos backups automáticos (30 mais recentes), backup ao sair quando houve alterações e restauração automática a partir do último backup se o livro-razão estiver ilegível.
- **Senhas no cofre do sistema:** a senha SMTP e a senha do backup criptografado ficam no KWallet (Secret Service, via `secret-tool`), nunca em texto puro no `settings.json`.

## Execução e Testes
```bash
PYTHONPATH=. python3 -m koin.main
PYTHONPATH=. QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
```

Os dados ficam em `~/.local/share/koink/` (cópias de segurança em `safety/`).
## Licença

Copyright © 2026 MarleyS439. Todos os direitos reservados.

O Koin é **software proprietário**. Qualquer pessoa ou empresa pode baixar, instalar e usar gratuitamente para fins pessoais ou profissionais. **Não** é permitido redistribuir, vender, modificar, criar versões derivadas ou reaproveitar o código em outros projetos sem autorização prévia por escrito. O código-fonte está disponível apenas para consulta e auditoria. Os termos completos estão em [LICENSE](LICENSE).
