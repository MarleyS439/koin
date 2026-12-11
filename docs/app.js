(function () {
  const root = document.documentElement;
  const themeBtn = document.getElementById("themeToggle");
  const themeLabel = document.getElementById("themeLabel");
  const sunIcon = document.getElementById("themeIconSun");
  const moonIcon = document.getElementById("themeIconMoon");
  const langBtn = document.getElementById("langToggle");
  const langLabel = document.getElementById("langLabel");

  const previewImg = document.getElementById("previewImage");
  const lightbox = document.getElementById("lightbox");
  const lightboxImg = document.getElementById("lightboxImg");
  const lightboxClose = document.getElementById("lightboxClose");

  // English comes from the page itself; these are the texts that are not in
  // the markup, plus the Portuguese translation.
  const extra = {
    en: {
      themeLight: "Light",
      themeDark: "Dark",
      btnCopied: "Copied"
    },
    pt: {
      themeLight: "Claro",
      themeDark: "Escuro",
      btnCopied: "Copiado"
    }
  };

  const pt = {
    panelBadge: "KDE Plasma 6",
    navFeatures: "Recursos",
    navPrivacy: "Privacidade",
    navScreens: "Telas",
    navInstall: "Instalar",
    navApps: "Mais apps",
    heroKicker: "Finanças pessoais no KDE Plasma · guardadas no seu computador · v0.3.0",
    heroTitle: "Veja para onde vai o seu dinheiro, sem entregar seus dados a ninguém",
    heroLead: "O Koin guarda carteiras, lançamentos, orçamentos, agendamentos e cofres num arquivo local e mostra para onde vai o dinheiro com gráficos, um calendário mensal e uma previsão de fluxo de caixa. Sem conta, sem telemetria e sem serviço na nuvem.",
    ctaInstall: "Instalar",
    ctaSource: "Código-fonte",
    chipLocal: "Sem conta, sem nuvem",
    chipLang: "English e Português (Brasil)",
    chipOinkoin: "Lê backups do Oinkoin",
    tabOverview: "Resumo",
    tabTransactions: "Lançamentos",
    tabForecast: "Previsões",
    tabBudgets: "Orçamentos",
    zoomHint: "Clique para ampliar",
    featEyebrow: "O que ele faz",
    featTitle: "Controle do dia a dia, com as contas feitas para você",
    featSub: "Registre o que entra e o que sai, planeje o que vem pela frente e deixe o Koin mostrar os padrões. Valores, números e datas usam o formato regional do sistema, e a moeda pode ser trocada em Configurações.",
    f1Title: "Lançamentos e Carteiras",
    f1Desc: "Despesas, receitas e transferências entre carteiras, com etiquetas, descrições, sugestões de título e importação rápida colando linhas CSV. Carteiras podem ser ocultadas, arquivadas ou deixadas fora dos totais, e cada uma tem o próprio extrato.",
    f2Title: "Categorias Fixas e Variáveis",
    f2Desc: "Marque cada categoria como Fixo ou Variável. As dicas de economia só sugerem cortes em gastos variáveis.",
    f3Title: "Agendamentos e Orçamentos",
    f3Desc: "Pagamentos únicos ou recorrentes (semanal, quinzenal, mensal, anual), calendário mensal com mapa de calor dos gastos e resumo diário, e tetos mensais por categoria com barras de progresso.",
    f4Title: "Cofres",
    f4Desc: "Reservas com meta opcional, fora dos totais das contas. Depósitos e resgates podem tirar ou devolver dinheiro de uma carteira.",
    f5Title: "Previsões e Investimentos",
    f5Desc: "Projeção de fluxo de caixa de 30 a 365 dias, a partir da sua média recente com sazonalidade por dia da semana mais os agendamentos, nos cenários cauteloso, esperado e favorável. E um simulador de juros compostos que considera a inflação.",
    f6Title: "Comportamento e Inteligência",
    f6Desc: "Taxa de poupança, gasto diário médio, principais categorias, padrão por dia da semana, gastos recorrentes e fora do normal, e dicas de economia. Opcionalmente, um modelo Ollama local escreve uma análise curta.",
    f7Title: "Relatórios",
    f7Desc: "CSV, planilha (.xlsx) e PDF de várias páginas com gráficos, para o período e a carteira que você escolher.",
    f8Title: "Backups Criptografados",
    f8Desc: "Backups nativos e criptografados do Koin (AES-256-GCM, com chave derivada da sua senha por scrypt), além de importação e exportação no formato de backup do Oinkoin. Os backups automáticos, na frequência que você escolher, mantêm os 30 mais recentes.",
    f9Title: "Em Casa no Plasma",
    f9Desc: "Ícones e cores Breeze, notificações com dicas ao longo do dia e vencimentos, ícone opcional na bandeja do sistema e senhas guardadas no KWallet.",
    privEyebrow: "Privacidade e segurança",
    privTitle: "Suas finanças ficam no seu computador",
    privSub: "O Koin não tem conta, telemetria nem serviço na nuvem. As únicas conexões de rede são as opcionais, que você mesmo configura.",
    p1Title: "Tudo Fica no Seu Computador",
    p1Desc: "O livro-razão, as configurações e as cópias de segurança ficam em <code>~/.local/share/koink/</code>, com permissões privadas (pasta 700, arquivos 600).",
    p2Title: "Dados que Resistem a Falhas",
    p2Desc: "A gravação atômica garante que uma falha ou queda de energia nunca deixe um arquivo pela metade. Uma cópia de segurança é feita antes de toda importação e, se o livro-razão ficar ilegível, o Koin o restaura a partir do último backup.",
    p3Title: "Modo Privacidade e Bloqueio",
    p3Desc: "O modo privacidade oculta todos os valores. O bloqueio opcional por senha (guardada só como hash scrypt) é ativado automaticamente quando a janela vai para a bandeja ou após um tempo sem uso, e a espera aumenta a cada tentativa errada.",
    p4Title: "Senhas no KWallet",
    p4Desc: "A senha SMTP e a senha dos backups automáticos criptografados ficam no KWallet, via <code>secret-tool</code>. Sem um cofre de senhas, o Koin avisa e as guarda num arquivo que só você pode ler.",
    p5Title: "Ollama, Só Quando Você Pede",
    p5Desc: "A análise por IA só roda quando você clica em <em>Analisar com Ollama</em>, e só com o servidor local em <code>127.0.0.1:11434</code>. Ela recebe números resumidos, não os seus lançamentos.",
    p6Title: "Recuperação sob Seu Controle",
    p6Desc: "Esqueceu a senha de bloqueio? Use um arquivo de reset de uso único ou um código de seis dígitos (válido por 15 minutos) enviado pelo seu próprio servidor SMTP. Nada mais se conecta à rede.",
    scrEyebrow: "Mais telas",
    scrTitle: "Um olhar mais de perto",
    scrSub: "Clique em qualquer captura para ampliar. Elas seguem o tema claro ou escuro escolhido no topo e usam dados fictícios, com a interface em inglês.",
    winWallets: "Koin — Carteiras",
    s1Title: "Carteiras",
    s1Desc: "Cada conta com o saldo, o valor inicial e o próprio extrato.",
    winCalendar: "Koin — Calendário",
    s2Title: "Calendário",
    s2Desc: "Um mapa de calor dos gastos do mês; clique em um dia para ver o resumo e os lançamentos.",
    winInsights: "Koin — Comportamento e IA",
    s3Title: "Comportamento e IA",
    s3Desc: "Taxa de poupança, padrões de gasto, gastos fora do normal e dicas que só mexem nos gastos variáveis.",
    winSettings: "Koin — Configurações",
    s4Title: "Configurações",
    s4Desc: "Moeda, backups automáticos e a pasta deles, notificações, o ícone na bandeja e o bloqueio por senha.",
    compatEyebrow: "Requisitos",
    compatTitle: "Feito para o KDE Plasma 6",
    cColComponent: "Requisito",
    cColDetails: "Detalhes",
    cRowDeskLabel: "Ambiente",
    cRowDeskVal: "KDE Plasma 6, ou outro ambiente com KDE Frameworks 6.",
    cRowRunLabel: "Necessário",
    cRowRunVal: "Python 3.11+, PySide6 6.6+, Kirigami, Qt Quick Controls/Dialogs e o pacote Python <code>cryptography</code>.",
    cRowRecLabel: "Recomendado",
    cRowRecVal: "<code>qqc2-desktop-style</code> (visual nativo do Plasma), <code>secret-tool</code> (libsecret, para guardar senhas no KWallet) e <code>notify-send</code> (libnotify).",
    cRowDistroLabel: "Distribuições",
    cRowDistroVal: "O instalador conhece os nomes dos pacotes no Arch Linux, Debian/Ubuntu, Fedora e openSUSE (e derivados) e mostra o comando exato se faltar algo.",
    cRowLangLabel: "Idioma",
    cRowLangVal: "A interface segue o idioma do sistema: inglês ou português do Brasil. Valores, números e datas usam o formato regional do sistema.",
    cRowOinkLabel: "Oinkoin",
    cRowOinkVal: "O Koin lê e grava o formato de backup do Oinkoin, um aplicativo de celular de terceiros. Ele não tem nenhuma ligação com o projeto Oinkoin.",
    cRowLicLabel: "Licença",
    cRowLicVal: "Proprietária, com download e uso gratuitos, para qualquer pessoa e em quantos computadores quiser. Redistribuir, vender ou modificar depende de autorização por escrito. Veja a <a href=\"https://github.com/MarleyS439/koin/blob/main/LICENSE\" target=\"_blank\" rel=\"noopener noreferrer\">LICENSE</a>.",
    instEyebrow: "Instalação",
    instTitle: "Um comando, sem root",
    instSub: "O instalador mostra o que vai fazer e pergunta antes. Ele copia o Koin para <code>~/.local/lib/koin</code> e adiciona o lançador <code>koin</code>, a entrada no menu e o ícone. Ele nunca usa sudo. Para atualizar, execute de novo.",
    tabScript: "Script de instalação",
    tabOptions: "Opções e desinstalação",
    tabPackages: "Pacotes do sistema",
    tabSource: "Pelo código",
    scriptTitle: "Instalar com curl",
    scriptNote: "Rode como seu usuário normal. Se faltar algum pacote do sistema, ele mostra o comando para a sua distribuição e para.",
    btnReadScript: "Ler o script",
    optTitle: "Opções do instalador",
    optNote: "As opções vão depois de bash -s --. Seus dados financeiros são mantidos, a menos que você peça --purge.",
    optDry: "Mostra cada passo sem alterar nada",
    optYes: "Não pede confirmação",
    optUninstall: "Remove o Koin; seus dados são mantidos",
    optPurge: "Também apaga seus dados do Koin, depois que você digitar DELETE",
    optDryTitle: "Ver o que ele faria",
    optUninstallTitle: "Desinstalar (mantém seus dados)",
    pkgTitle: "Instale as dependências antes",
    pkgNote: "O instalador verifica tudo isso para você. Se faltar apenas o pacote Python cryptography, ele pode instalá-lo num ambiente privado.",
    pkgSuseNote: "No openSUSE Leap, os pacotes do Qt 6 / KF6 podem exigir uma versão mais nova ou os repositórios do KDE.",
    pkgDebNote: "Os nomes dos pacotes podem variar entre versões do Debian/Ubuntu; o KDE neon e o Ubuntu 24.10+ já os trazem.",
    sourceTitle: "Pelo repositório",
    sourceNote: "O mesmo instalador, a partir de uma cópia que você pode ler antes. Ele instala da cópia local em vez de baixar.",
    runTitle: "Ou rode sem instalar",
    btnCopy: "Copiar",
    footLicense: "Proprietário, com download e uso gratuitos",
    footRepo: "Repositório",
    footLicenseLink: "Licença",
    footApps: "Todos os apps",
    footNote: "O Koin é um projeto independente, não feito pelo KDE. KDE® e Plasma® são marcas registradas da KDE e.V. O Oinkoin é um aplicativo de terceiros, de outros autores; o Koin apenas lê e grava o formato de backup dele."
  };

  // Snapshot of the English texts that ship in the markup.
  const en = {};
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    en[el.getAttribute("data-i18n")] = el.textContent.trim();
  });
  document.querySelectorAll("[data-i18n-html]").forEach((el) => {
    en[el.getAttribute("data-i18n-html")] = el.innerHTML.trim();
  });
  const strings = { en: en, pt: pt };

  let currentLang = "en";
  let currentScreen = "overview";

  function resolvedDark() {
    const mode = root.getAttribute("data-theme");
    if (mode === "dark") return true;
    if (mode === "light") return false;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  }

  function shotSrc(name) {
    return "screenshots/" + name + (resolvedDark() ? "-dark" : "") + ".png";
  }

  function syncShots() {
    document.querySelectorAll("img[data-shot]").forEach((img) => {
      const src = shotSrc(img.getAttribute("data-shot"));
      if (img.getAttribute("src") !== src) img.setAttribute("src", src);
    });
  }

  function syncThemeUI() {
    const isDark = resolvedDark();
    sunIcon.style.display = isDark ? "block" : "none";
    moonIcon.style.display = isDark ? "none" : "block";
    themeLabel.textContent = isDark ? extra[currentLang].themeLight : extra[currentLang].themeDark;
    syncShots();
  }

  function applyLang(lang) {
    currentLang = lang;
    root.setAttribute("data-lang", lang);
    root.lang = lang === "pt" ? "pt-BR" : "en";
    langLabel.textContent = lang === "pt" ? "EN" : "PT";
    const dict = strings[lang];
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      if (dict[key] !== undefined) el.textContent = dict[key];
    });
    document.querySelectorAll("[data-i18n-html]").forEach((el) => {
      const key = el.getAttribute("data-i18n-html");
      if (dict[key] !== undefined) el.innerHTML = dict[key];
    });
    syncThemeUI();
  }

  themeBtn.addEventListener("click", () => {
    root.setAttribute("data-theme", resolvedDark() ? "light" : "dark");
    syncThemeUI();
  });

  if (window.matchMedia) {
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", syncThemeUI);
  }

  langBtn.addEventListener("click", () => {
    applyLang(currentLang === "pt" ? "en" : "pt");
  });

  document.querySelectorAll(".win-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      currentScreen = btn.getAttribute("data-screen");
      document.querySelectorAll(".win-tab").forEach((b) => {
        const active = b === btn;
        b.classList.toggle("active", active);
        b.setAttribute("aria-selected", active ? "true" : "false");
      });
      previewImg.setAttribute("data-shot", currentScreen);
      syncShots();
    });
  });

  document.querySelectorAll(".inst-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.getAttribute("data-install");
      document.querySelectorAll(".inst-tab").forEach((b) => {
        const active = b === btn;
        b.classList.toggle("active", active);
        b.setAttribute("aria-selected", active ? "true" : "false");
      });
      document.querySelectorAll(".install-pane").forEach((pane) => {
        pane.classList.toggle("active", pane.id === "pane-" + target);
      });
    });
  });

  document.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const codeEl = document.getElementById(btn.getAttribute("data-copy"));
      if (!codeEl) return;
      try {
        await navigator.clipboard.writeText(codeEl.textContent.trim());
        btn.textContent = extra[currentLang].btnCopied;
        setTimeout(() => {
          btn.textContent = strings[currentLang].btnCopy;
        }, 1600);
      } catch (_) {}
    });
  });

  document.querySelectorAll(".viewport-zoom").forEach((btn) => {
    btn.addEventListener("click", () => {
      const img = btn.querySelector("img");
      lightboxImg.src = img.src;
      lightboxImg.alt = img.alt;
      lightbox.hidden = false;
    });
  });

  lightboxClose.addEventListener("click", () => {
    lightbox.hidden = true;
  });

  lightbox.addEventListener("click", (e) => {
    if (e.target === lightbox) lightbox.hidden = true;
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !lightbox.hidden) lightbox.hidden = true;
  });

  const preferred = (navigator.languages && navigator.languages[0]) || navigator.language || "en";
  applyLang(preferred.toLowerCase().startsWith("pt") ? "pt" : "en");
})();
