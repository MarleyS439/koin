<div align="center">
  <img src="data/io.github.marleys439.koin.svg" width="96" height="96" alt="Koin icon" />
  <h1>Koin</h1>
  <p><strong>Personal finance for KDE Plasma: spending, budgets and forecasts, kept on your computer</strong></p>
  <p>
    <a href="https://github.com/MarleyS439/koin/releases/latest"><img src="https://img.shields.io/github/v/release/MarleyS439/koin" alt="Latest release" /></a>
    <img src="https://img.shields.io/badge/Desktop-KDE%20Plasma%206-1D99F3.svg" alt="KDE Plasma 6" />
    <img src="https://img.shields.io/badge/Qt-6.6%2B%20%2F%20PySide6-41CD52.svg" alt="Qt 6.6+ / PySide6" />
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB.svg" alt="Python 3.11+" />
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-Proprietary%2C%20free%20to%20use-lightgrey.svg" alt="License: proprietary, free to use" /></a>
  </p>
  <p>
    <a href="https://marleys439.github.io/koin/"><strong>Website</strong></a> ·
    <a href="#install"><strong>Install</strong></a> ·
    <a href="https://marleys439.github.io/">More apps</a> ·
    <a href="README.pt-BR.md">Português (Brasil)</a>
  </p>
</div>

---

**Koin** is a personal finance manager for **KDE Plasma 6** (**Python / PySide6 / Qt Quick / Kirigami**). It keeps your wallets, transactions, budgets, scheduled payments and savings vaults in a local file, and shows where the money goes with charts, a monthly calendar and a cash-flow forecast. It can import and export backups in the file format of Oinkoin, a third-party mobile app (Koin is not affiliated with it).

The interface follows the system language: **English** and **Brazilian Portuguese**. Money, numbers and dates use the system locale; the currency can be changed in Settings.

## Screenshots

<p align="center">
  <img src="docs/screenshots/overview.png" width="49%" alt="Summary: total balance, income, expenses, wallets and monthly flow" />
  <img src="docs/screenshots/transactions.png" width="49%" alt="Transactions with categories, tags and fixed/variable labels" />
  <img src="docs/screenshots/forecast.png" width="49%" alt="Cash-flow forecast with three scenarios" />
  <img src="docs/screenshots/budgets-dark.png" width="49%" alt="Monthly budgets in Breeze Dark" />
  <img src="docs/screenshots/calendar.png" width="49%" alt="Financial calendar with a spending heat map" />
  <img src="docs/screenshots/insights-dark.png" width="49%" alt="Behavior and savings tips in Breeze Dark" />
</p>

The screenshots use made-up sample data.

## Features

1. **Transactions and wallets:** expenses, income and transfers between wallets, full editing, tags (`#`), descriptions, title suggestions from earlier entries and quick import by pasting CSV lines. Wallets can be hidden, archived or left out of the totals (for example a meal or transit card), and each has its own statement.
2. **Categories, fixed and variable:** every category can be marked *Fixed* or *Variable*. Savings tips only ever suggest cutting variable spending.
3. **Scheduled payments and budgets:** recurring or one-off payments (once, weekly, every two weeks, monthly, yearly) that you record or mark as done, a monthly calendar with a spending heat map and a daily summary, and monthly spending limits per category with progress bars.
4. **Vaults:** savings pots with an optional goal, kept out of the account totals; deposits and withdrawals can move money from or to a wallet.
5. **Forecasts and investments:** a cash-flow projection for 30 to 365 days (recent average with weekday seasonality plus scheduled payments) in cautious, expected and favorable scenarios, and a compound-interest simulator that accounts for inflation.
6. **Behavior and insights:** savings rate, daily burn rate, top categories, weekday pattern, recurring expenses detected, unusual expenses (compared with the category median) and savings tips. Optionally, a local **Ollama** model writes a short analysis.
7. **Reports:** CSV, spreadsheet (**.xlsx**, generated without extra libraries) and a multi-page **PDF** with charts, for the selected period and wallet.
8. **Backups:** native `.kbackup.json`, encrypted `.kbackup.enc` (AES-256-GCM with a key derived from your password by scrypt) and Oinkoin-format `*_obackup.json`. Automatic backups on a schedule you choose (optionally encrypted), the 30 most recent are kept, and a backup is made on exit when something changed.
9. **Data protection:** atomic writes (a crash or power cut never leaves a half-written file), private permissions (700/600), a safety copy before every import, and automatic recovery from the latest backup if the ledger file cannot be read.
10. **Privacy and lock:** privacy mode hides all amounts; an optional password lock (stored only as a scrypt hash) with auto-lock when the window goes to the tray or after a period without use, a growing wait after wrong attempts, and recovery with a one-time reset file or a code sent by e-mail through your own SMTP server.
11. **Plasma integration:** Breeze icons and colors, desktop notifications (morning, afternoon and evening tips, payments due), optional system-tray icon, and passwords kept in **KWallet**.

## Install

Run this as your normal user (no root):

```bash
curl -fsSL https://raw.githubusercontent.com/MarleyS439/koin/main/install.sh | bash
```

The installer shows what it is going to do and asks before doing it. It copies Koin to `~/.local/lib/koin` and adds the `koin` launcher, the menu entry, the icon and the AppStream metadata under `~/.local`. It never uses `sudo`: if a system package is missing, it prints the exact command for Arch, Debian/Ubuntu, Fedora or openSUSE and stops. If only the Python `cryptography` package is missing, it can install it into a private environment inside `~/.local/lib/koin`.

Useful options (add them after `bash -s --`, e.g. `curl … | bash -s -- --dry-run`):

| Option | What it does |
| --- | --- |
| `--dry-run` | Shows every step without changing anything |
| `--yes` | Does not ask for confirmation |
| `--uninstall` | Removes Koin; your data is kept |
| `--uninstall --purge` | Also deletes your Koin data, after you type `DELETE` |

Running the installer again updates Koin in place.

**Requirements:** KDE Plasma 6 (or another desktop with KDE Frameworks 6), Python 3.11+, PySide6 6.6+, Kirigami, Qt Quick Controls/Dialogs and the Python `cryptography` package. Recommended: `qqc2-desktop-style` (native Plasma look), `secret-tool` (libsecret, to keep passwords in KWallet) and `notify-send` (libnotify). On Arch Linux:

```bash
sudo pacman -S --needed pyside6 kirigami qqc2-desktop-style python-cryptography libsecret libnotify
```

## Usage

* On the first start Koin creates an empty ledger with one wallet and two categories. If an Oinkoin-format backup (`*_obackup.json`) is in the default backup folder, it is imported instead.
* To bring in existing data, use **Settings → Import Backup** (Koin or Oinkoin format) or **Transactions → Paste CSV**. Lines look like `date;title;amount;type;category`, with the date in your system format.
* Add entries with **New Transaction**; choose a period at the top of the Summary and Behavior & AI pages; export reports from the **Export** menu.
* **Settings** holds the currency, automatic backups and their folder (default: `Koin Backups` in your Documents folder), notifications, the system tray and the password lock.

## Privacy and security

* **Everything stays local.** Your ledger, settings and safety copies are in `~/.local/share/koink/` (folder 700, files 600). Koin has no account, no telemetry and no cloud service.
* **Passwords:** the SMTP password and the password of encrypted automatic backups are stored in KWallet (Secret Service, via `secret-tool`). If no password vault is available, Koin warns you and keeps them in `settings.json` with permission 600. The lock password and reset codes are stored only as scrypt hashes.
* **Ollama (optional):** only used when you press *Analyze with Ollama*, and only with the local server at `127.0.0.1:11434`. Koin sends summary figures, not your transactions: savings rate, fixed/variable/unclassified totals, weekend share, the busiest weekday, the number of small purchases, the forecast and current balance, and up to two unusual expenses (first 18 characters of the title, category and how far above normal).
* **E-mail (optional):** only used for password recovery. Koin connects to the SMTP server you configure (STARTTLS or SSL) and sends a six-digit code, valid for 15 minutes, to your recovery address.
* **Notifications** are shown locally with `notify-send`. Nothing else connects to the network.

## Build and development

```bash
# Run from the source folder
PYTHONPATH=. python3 -m koin.main

# Tests (no real data or KWallet is used)
KOIN_NO_KEYRING=1 PYTHONPATH=. QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v

# After changing user-visible text: extract strings and compile translations (needs Qt 6 lupdate/lrelease)
tools/update-translations.sh

# Regenerate docs/screenshots (Breeze Light and Dark, sample data in a throwaway home folder)
tools/screenshots.sh
```

Source strings are in English: `tr()` in Python (`koin/i18n.py`) and `qsTr()` in QML. The Brazilian Portuguese translation is `koin/translations/koin_pt_BR.ts`; the compiled `.qm` file is committed, so users need no translation tools. A test checks that every string is translated.

The license allows running and installing the official, unmodified source code for your own use.

## License

Copyright © 2026 MarleyS439. All rights reserved.

Koin is **proprietary software**. Anyone, including companies, may download it and install and use it for free, on any number of computers. Redistributing it (including on the AUR, Flathub or app stores), selling it, modifying it, creating derivative versions or reusing the code in other projects is **not** allowed without written permission. The source code is public for reference and security review only. See [LICENSE](LICENSE) for the full terms; to ask for other permissions, open an issue.

Oinkoin is a third-party app by other authors; Koin only reads and writes its backup format. Third-party libraries used by Koin (Qt, PySide6, KDE Frameworks, cryptography) remain under their own licenses. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
