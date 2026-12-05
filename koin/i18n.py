"""Interface language and locale-aware formatting.

The source strings are in English. Translations live in ``koin/translations``
as Qt ``.ts`` files (edited by hand or with Qt Linguist) and compiled ``.qm``
files, which are shipped with the app, so no extra tool is needed at runtime.
The language follows the system locale (``LANG``/``LANGUAGE``), falling back to
English.

Python code calls :func:`tr`, QML calls ``qsTr()``. ``tools/update-translations.sh``
extracts both with ``lupdate`` and compiles them with ``lrelease``.
"""

from __future__ import annotations

import datetime
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QTimeZone, QTranslator

TRANSLATIONS_DIR = Path(__file__).resolve().parent / "translations"

# Common currencies offered in Settings. Any other ISO code typed by the user is
# shown with the code itself as the symbol.
CURRENCY_SYMBOLS: dict[str, str] = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "BRL": "R$",
    "CAD": "CA$",
    "AUD": "A$",
    "JPY": "¥",
    "CHF": "CHF",
    "MXN": "MX$",
    "ARS": "AR$",
    "INR": "₹",
    "CNY": "CN¥",
}

_currency_override = ""
_translators: list[QTranslator] = []


def tr(text: str, **kwargs: object) -> str:
    """Translates ``text`` (English source) and fills ``{name}`` placeholders."""
    out = QCoreApplication.translate("", text)
    return out.format(**kwargs) if kwargs else out


def install_translators(app: QCoreApplication, locale: QLocale | None = None) -> str:
    """Loads the Koin and Qt translations for the system language.

    Returns the language that was loaded (for example ``pt_BR``) or ``""`` when
    the interface stays in English.
    """
    loc = locale or QLocale.system()
    if loc.language() == QLocale.Language.C:
        loc = QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)
    QLocale.setDefault(loc)
    for old in _translators:
        app.removeTranslator(old)
    _translators.clear()

    loaded = ""
    koin_tr = QTranslator(app)
    if koin_tr.load(loc, "koin", "_", str(TRANSLATIONS_DIR)):
        app.installTranslator(koin_tr)
        _translators.append(koin_tr)
        loaded = Path(koin_tr.filePath()).stem.removeprefix("koin_")

    qt_dir = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    for name in ("qtbase", "qtdeclarative"):
        qt_tr = QTranslator(app)
        if qt_tr.load(loc, name, "_", qt_dir):
            app.installTranslator(qt_tr)
            _translators.append(qt_tr)
    return loaded


# ---------------------------------------------------------------- money
def set_currency(code: str) -> None:
    """Sets the currency picked by the user ("" follows the system locale)."""
    global _currency_override
    _currency_override = (code or "").strip().upper()


def currency_code() -> str:
    if _currency_override:
        return _currency_override
    code = QLocale().currencySymbol(QLocale.CurrencySymbolFormat.CurrencyIsoCode)
    return code or "USD"


def currency_symbol() -> str:
    if _currency_override:
        return CURRENCY_SYMBOLS.get(_currency_override, _currency_override)
    loc = QLocale()
    sym = loc.currencySymbol(QLocale.CurrencySymbolFormat.CurrencySymbol)
    return sym or CURRENCY_SYMBOLS.get(currency_code(), "$")


def money(value: float, decimals: int = 2) -> str:
    """Formats ``value`` as money in the current locale and currency (``-$1,234.50``)."""
    v = float(value or 0.0)
    text = QLocale().toCurrencyString(abs(v), currency_symbol(), decimals)
    return ("-" + text) if v < 0 and round(abs(v), decimals) > 0 else text


def number(value: float, decimals: int = 1) -> str:
    return QLocale().toString(float(value or 0.0), "f", decimals)


# ---------------------------------------------------------------- dates
def local_timezone_name() -> str:
    """IANA name of the system time zone (stored in Oinkoin records), e.g. Europe/Berlin."""
    try:
        name = bytes(QTimeZone.systemTimeZoneId().data()).decode("ascii")
    except Exception:
        name = ""
    return name or "UTC"


def _date_order() -> tuple[str, str]:
    """Returns the field order ("dmy", "mdy" or "ymd") and separator of the locale."""
    fmt = QLocale().dateFormat(QLocale.FormatType.ShortFormat)
    positions = {k: fmt.find(k) for k in ("d", "M", "y")}
    if any(p < 0 for p in positions.values()):
        return "dmy", "/"
    order = "".join(k.lower() for k, _ in sorted(positions.items(), key=lambda kv: kv[1]))
    if order not in ("dmy", "mdy", "ymd"):
        order = "dmy"
    sep = next((ch for ch in fmt if not ch.isalpha() and not ch.isspace()), "/")
    return order, sep


def date_format() -> str:
    """strftime pattern for dates typed and shown in the app (always 4-digit year)."""
    order, sep = _date_order()
    parts = {"d": "%d", "m": "%m", "y": "%Y"}
    return sep.join(parts[k] for k in order)


def day_month_format() -> str:
    """strftime pattern without the year, for chart labels (e.g. %m/%d)."""
    fmt = date_format()
    sep = fmt[2] if fmt.startswith("%d") or fmt.startswith("%m") else fmt[3]
    return sep.join(p for p in fmt.split(sep) if p != "%Y")


def datetime_format() -> str:
    return date_format() + " %H:%M"


def date_placeholder() -> str:
    """Human hint for the date format, e.g. MM/DD/YYYY (DD/MM/AAAA in Portuguese)."""
    order, sep = _date_order()
    names = {"d": tr("DD"), "m": tr("MM"), "y": tr("YYYY")}
    return sep.join(names[k] for k in order)


def format_date(value: datetime.date | datetime.datetime) -> str:
    return value.strftime(date_format())


def format_datetime(value: datetime.datetime) -> str:
    return value.strftime(datetime_format())


def date_input_formats(with_time: bool = True) -> list[str]:
    """Formats accepted when parsing dates: the locale's first, then ISO, then the other order."""
    main = date_format()
    sep = main[2]
    other = sep.join(["%m", "%d", "%Y"]) if main.startswith("%d") else sep.join(["%d", "%m", "%Y"])
    bases = [main, "%Y-%m-%d", other]
    if "/" not in main:
        bases.append("%d/%m/%Y")
    out: list[str] = []
    for base in dict.fromkeys(bases):
        if with_time:
            out += [base + " %H:%M:%S", base + " %H:%M", base + "T%H:%M:%S", base + "T%H:%M"]
        out.append(base)
    return out


def parse_date(text: str) -> datetime.date | None:
    txt = (text or "").strip()
    if not txt:
        return None
    for fmt in date_input_formats(with_time=False):
        try:
            return datetime.datetime.strptime(txt, fmt).date()
        except ValueError:
            continue
    return None


def parse_datetime(text: str) -> datetime.datetime | None:
    txt = (text or "").strip()
    if not txt:
        return None
    for fmt in date_input_formats(with_time=True):
        try:
            return datetime.datetime.strptime(txt, fmt)
        except ValueError:
            continue
    return None


def month_name(month: int, short: bool = False) -> str:
    fmt = QLocale.FormatType.ShortFormat if short else QLocale.FormatType.LongFormat
    name = QLocale().standaloneMonthName(int(month), fmt)
    return name[:1].upper() + name[1:]


def month_year(year: int, month: int) -> str:
    return f"{month_name(month)} {year}"


def weekday_name(index_monday0: int, short: bool = True) -> str:
    """Weekday name for 0=Monday … 6=Sunday."""
    fmt = QLocale.FormatType.ShortFormat if short else QLocale.FormatType.LongFormat
    name = QLocale().dayName(int(index_monday0) + 1, fmt)
    if short:
        name = name.rstrip(".")
    return name[:1].upper() + name[1:]
