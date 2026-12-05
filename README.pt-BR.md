<div align="center">
  <img src="data/io.github.marleys439.koin.svg" width="96" height="96" alt="Ícone do Koin" />
  <h1>Koin</h1>
  <p><strong>Finanças pessoais no KDE Plasma: gastos, orçamentos e previsões, guardados no seu computador</strong></p>
  <p>
    <a href="https://github.com/MarleyS439/koin/releases/latest"><img src="https://img.shields.io/github/v/release/MarleyS439/koin" alt="Versão mais recente" /></a>
    <img src="https://img.shields.io/badge/Desktop-KDE%20Plasma%206-1D99F3.svg" alt="KDE Plasma 6" />
    <img src="https://img.shields.io/badge/Qt-6.6%2B%20%2F%20PySide6-41CD52.svg" alt="Qt 6.6+ / PySide6" />
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB.svg" alt="Python 3.11+" />
    <a href="LICENSE"><img src="https://img.shields.io/badge/Licen%C3%A7a-Propriet%C3%A1ria%2C%20uso%20gratuito-lightgrey.svg" alt="Licença: proprietária, uso gratuito" /></a>
  </p>
  <p>
    <a href="https://marleys439.github.io/koin/"><strong>Site</strong></a> ·
    <a href="#instalação"><strong>Instalação</strong></a> ·
    <a href="https://marleys439.github.io/">Mais apps</a> ·
    <a href="README.md">English</a>
  </p>
</div>

---

O **Koin** é um gerenciador de finanças pessoais para o **KDE Plasma 6** (**Python / PySide6 / Qt Quick / Kirigami**). Ele guarda carteiras, lançamentos, orçamentos, agendamentos e cofres num arquivo local e mostra para onde vai o dinheiro com gráficos, um calendário mensal e uma previsão de fluxo de caixa. Ele importa e exporta backups no formato de arquivo do Oinkoin, um aplicativo de celular de terceiros (o Koin não tem nenhuma ligação com ele).

A interface segue o idioma do sistema: **inglês** e **português do Brasil**. Valores, números e datas usam o formato regional do sistema; a moeda pode ser trocada em Configurações.

## Capturas de tela

<p align="center">
  <img src="docs/screenshots/overview.png" width="49%" alt="Resumo: saldo total, receitas, despesas, carteiras e fluxo mensal" />
  <img src="docs/screenshots/transactions.png" width="49%" alt="Lançamentos com categorias, etiquetas e marcação fixo/variável" />
  <img src="docs/screenshots/forecast.png" width="49%" alt="Previsão de fluxo de caixa com três cenários" />
  <img src="docs/screenshots/budgets-dark.png" width="49%" alt="Orçamentos mensais no Breeze Escuro" />
  <img src="docs/screenshots/calendar.png" width="49%" alt="Calendário financeiro com mapa de calor dos gastos" />
  <img src="docs/screenshots/insights-dark.png" width="49%" alt="Comportamento e dicas de economia no Breeze Escuro" />
</p>

As capturas usam dados fictícios, com a interface em inglês.

## Funcionalidades

1. **Lançamentos e carteiras:** despesas, receitas e transferências entre carteiras, edição completa, etiquetas (`#`), descrições, sugestões de título a partir de lançamentos anteriores e importação rápida colando linhas CSV. Carteiras podem ser ocultadas, arquivadas ou deixadas fora dos totais (por exemplo, um vale-refeição ou bilhete de transporte), e cada uma tem o próprio extrato.
2. **Categorias fixas e variáveis:** cada categoria pode ser marcada como *Fixo* ou *Variável*. As dicas de economia só sugerem cortes em gastos variáveis.
3. **Agendamentos e orçamentos:** pagamentos únicos ou recorrentes (único, semanal, quinzenal, mensal, anual) que você efetiva ou marca como concluídos, calendário mensal com mapa de calor dos gastos e resumo diário, e tetos mensais de gasto por categoria com barras de progresso.
4. **Cofres:** reservas com meta opcional, fora dos totais das contas; depósitos e resgates podem tirar ou devolver dinheiro de uma carteira.
5. **Previsões e investimentos:** projeção de fluxo de caixa de 30 a 365 dias (média recente com sazonalidade por dia da semana mais os agendamentos) nos cenários cauteloso, esperado e favorável, e simulador de juros compostos que considera a inflação.
6. **Comportamento e inteligência:** taxa de poupança, gasto diário médio, principais categorias, padrão por dia da semana, gastos recorrentes detectados, gastos fora do normal (comparados com a mediana da categoria) e dicas de economia. Opcionalmente, um modelo **Ollama** local escreve uma análise curta.
7. **Relatórios:** CSV, planilha (**.xlsx**, gerada sem bibliotecas extras) e **PDF** de várias páginas com gráficos, para o período e a carteira escolhidos.
8. **Backups:** `.kbackup.json` nativo, `.kbackup.enc` criptografado (AES-256-GCM com chave derivada da sua senha por scrypt) e `*_obackup.json` no formato do Oinkoin. Backups automáticos na frequência que você escolher (opcionalmente criptografados), os 30 mais recentes são mantidos, e um backup é feito ao sair quando houve alterações.
9. **Proteção dos dados:** gravação atômica (uma queda de energia nunca deixa um arquivo pela metade), permissões privadas (700/600), cópia de segurança antes de toda importação e restauração automática a partir do último backup se o arquivo do livro-razão estiver ilegível.
10. **Privacidade e bloqueio:** o modo privacidade oculta todos os valores; bloqueio opcional por senha (guardada só como hash scrypt), com bloqueio automático quando a janela vai para a bandeja ou após um tempo sem uso, espera crescente depois de tentativas erradas, e recuperação com arquivo de reset de uso único ou código enviado por e-mail pelo seu próprio servidor SMTP.
11. **Integração com o Plasma:** ícones e cores Breeze, notificações (dicas de manhã, à tarde e à noite, vencimentos), ícone opcional na bandeja do sistema e senhas guardadas no **KWallet**.

## Instalação

Rode como seu usuário normal (sem root):

```bash
curl -fsSL https://raw.githubusercontent.com/MarleyS439/koin/main/install.sh | bash
```

O instalador mostra o que vai fazer e pergunta antes de fazer. Ele copia o Koin para `~/.local/lib/koin` e adiciona o lançador `koin`, a entrada no menu, o ícone e os metadados AppStream em `~/.local`. Ele nunca usa `sudo`: se faltar algum pacote do sistema, mostra o comando exato para Arch, Debian/Ubuntu, Fedora ou openSUSE e para. Se faltar apenas o pacote Python `cryptography`, ele pode instalá-lo num ambiente privado dentro de `~/.local/lib/koin`.

Opções úteis (coloque depois de `bash -s --`, por exemplo `curl … | bash -s -- --dry-run`):

| Opção | O que faz |
| --- | --- |
| `--dry-run` | Mostra cada passo sem alterar nada |
| `--yes` | Não pede confirmação |
| `--uninstall` | Remove o Koin; seus dados são mantidos |
| `--uninstall --purge` | Também apaga seus dados do Koin, depois que você digitar `DELETE` |

Rodar o instalador de novo atualiza o Koin no lugar.

**Requisitos:** KDE Plasma 6 (ou outro ambiente com KDE Frameworks 6), Python 3.11+, PySide6 6.6+, Kirigami, Qt Quick Controls/Dialogs e o pacote Python `cryptography`. Recomendados: `qqc2-desktop-style` (visual nativo do Plasma), `secret-tool` (libsecret, para guardar senhas no KWallet) e `notify-send` (libnotify). No Arch Linux:

```bash
sudo pacman -S --needed pyside6 kirigami qqc2-desktop-style python-cryptography libsecret libnotify
```

## Uso

* Na primeira abertura, o Koin cria um livro-razão vazio com uma carteira e duas categorias. Se houver um backup no formato do Oinkoin (`*_obackup.json`) na pasta padrão de backups, ele é importado.
* Para trazer dados que você já tem, use **Configurações → Importar Backup** (formato Koin ou Oinkoin) ou **Lançamentos → Colar CSV**. As linhas seguem o modelo `data;título;valor;tipo;categoria`, com a data no formato do seu sistema.
* Adicione lançamentos com **Novo Lançamento**; escolha o período no topo das páginas Resumo e Comportamento; exporte relatórios pelo menu **Exportar**.
* Em **Configurações** ficam a moeda, os backups automáticos e a pasta deles (padrão: `Koin Backups` na sua pasta Documentos), as notificações, a bandeja do sistema e o bloqueio por senha.

## Privacidade e segurança

* **Tudo fica no seu computador.** O livro-razão, as configurações e as cópias de segurança ficam em `~/.local/share/koink/` (pasta 700, arquivos 600). O Koin não tem conta, telemetria nem serviço na nuvem.
* **Senhas:** a senha SMTP e a senha dos backups automáticos criptografados ficam no KWallet (Secret Service, via `secret-tool`). Se não houver cofre de senhas disponível, o Koin avisa e as guarda no `settings.json` com permissão 600. A senha de bloqueio e os códigos de reset são guardados apenas como hashes scrypt.
* **Ollama (opcional):** só é usado quando você clica em *Analisar com Ollama*, e só com o servidor local em `127.0.0.1:11434`. O Koin envia números resumidos, não os seus lançamentos: taxa de poupança, totais fixos/variáveis/não classificados, participação do fim de semana, o dia da semana com mais gastos, a quantidade de compras pequenas, a previsão e o saldo atual, e até dois gastos fora do normal (os primeiros 18 caracteres do título, a categoria e quanto acima do normal).
* **E-mail (opcional):** só é usado para recuperar a senha. O Koin se conecta ao servidor SMTP que você configurar (STARTTLS ou SSL) e envia um código de seis dígitos, válido por 15 minutos, para o seu e-mail de recuperação.
* **Notificações** são exibidas localmente com `notify-send`. Nada mais se conecta à rede.

## Compilação e desenvolvimento

```bash
# Rodar a partir da pasta do código-fonte
PYTHONPATH=. python3 -m koin.main

# Testes (não usam dados reais nem o KWallet)
KOIN_NO_KEYRING=1 PYTHONPATH=. QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v

# Depois de mudar textos da interface: extrair e compilar as traduções (precisa do lupdate/lrelease do Qt 6)
tools/update-translations.sh

# Gerar de novo docs/screenshots (Breeze claro e escuro, dados de exemplo numa pasta pessoal temporária)
tools/screenshots.sh
```

Os textos de origem estão em inglês: `tr()` no Python (`koin/i18n.py`) e `qsTr()` no QML. A tradução para português do Brasil é `koin/translations/koin_pt_BR.ts`; o arquivo `.qm` compilado fica no repositório, então quem usa não precisa de ferramentas de tradução. Um teste verifica se todos os textos estão traduzidos.

A licença permite executar e instalar o código-fonte oficial, sem alterações, para uso próprio.

## Licença

Copyright © 2026 MarleyS439. Todos os direitos reservados.

O Koin é **software proprietário**. Qualquer pessoa ou empresa pode baixar, instalar e usar gratuitamente, em quantos computadores quiser. **Não** é permitido redistribuir (inclusive no AUR, Flathub ou lojas de aplicativos), vender, modificar, criar versões derivadas ou reaproveitar o código em outros projetos sem autorização por escrito. O código-fonte é público apenas para consulta e auditoria de segurança. Os termos completos estão em [LICENSE](LICENSE); para pedir outras autorizações, abra uma issue.

O Oinkoin é um aplicativo de terceiros, de outros autores; o Koin apenas lê e grava o formato de backup dele. As bibliotecas de terceiros usadas pelo Koin (Qt, PySide6, KDE Frameworks, cryptography) continuam sob as próprias licenças. Veja [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
