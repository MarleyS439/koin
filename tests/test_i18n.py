"""Checks that the Brazilian Portuguese translation covers every string and that
locale formatting (money, dates) follows the selected language."""

from __future__ import annotations

import _isolate  # noqa: F401  (must come before koin imports)

import ast
import datetime
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PySide6.QtCore import QLocale, QTranslator

from koin import i18n

ROOT = Path(__file__).resolve().parent.parent
TS_FILE = ROOT / "koin" / "translations" / "koin_pt_BR.ts"
QM_FILE = ROOT / "koin" / "translations" / "koin_pt_BR.qm"

_QSTR = re.compile(r'qsTr\(\s*"((?:[^"\\]|\\.)*)"\s*(?:,\s*"((?:[^"\\]|\\.)*)"\s*)?\)')
_PY_PH = re.compile(r"\{[a-z_]+\}")
_QT_PH = re.compile(r"%\d")


def _messages() -> list[tuple[str, str, str | None, str, str | None]]:
    out = []
    for ctx in ET.parse(TS_FILE).getroot().findall("context"):
        name = ctx.findtext("name") or ""
        for msg in ctx.findall("message"):
            tr_el = msg.find("translation")
            out.append((name, msg.findtext("source") or "", msg.findtext("comment"), tr_el.text or "", tr_el.get("type")))
    return out


def _js_unescape(text: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), text)


def _python_sources() -> set[str]:
    found: set[str] = set()
    for py in (ROOT / "koin").glob("*.py"):
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "tr"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                found.add(node.args[0].value)
    return found


def _qml_sources() -> set[tuple[str, str | None]]:
    found: set[tuple[str, str | None]] = set()
    for qml in (ROOT / "koin" / "qml").glob("*.qml"):
        for m in _QSTR.finditer(qml.read_text(encoding="utf-8")):
            found.add((_js_unescape(m.group(1)), _js_unescape(m.group(2)) if m.group(2) is not None else None))
    return found


class TestTranslations(unittest.TestCase):
    def test_every_message_is_translated(self) -> None:
        msgs = _messages()
        self.assertGreater(len(msgs), 500)
        for ctx, src, _comment, trans, kind in msgs:
            with self.subTest(source=src):
                self.assertNotIn(kind, ("unfinished", "vanished", "obsolete"))
                self.assertTrue(trans.strip(), f"empty translation for {src!r}")
                self.assertEqual(sorted(_PY_PH.findall(src)), sorted(_PY_PH.findall(trans)))
                self.assertEqual(sorted(_QT_PH.findall(src)), sorted(_QT_PH.findall(trans)))

    def test_every_source_string_is_in_the_catalog(self) -> None:
        msgs = _messages()
        py_catalog = {src for ctx, src, _c, _t, _k in msgs if ctx == ""}
        qml_catalog = {(src, comment) for ctx, src, comment, _t, _k in msgs if ctx == "Main"}
        missing_py = _python_sources() - py_catalog
        missing_qml = _qml_sources() - qml_catalog
        self.assertFalse(missing_py, f"run tools/update-translations.sh; missing: {sorted(missing_py)[:10]}")
        self.assertFalse(missing_qml, f"run tools/update-translations.sh; missing: {sorted(missing_qml)[:10]}")

    def test_compiled_qm_matches_ts(self) -> None:
        translator = QTranslator()
        self.assertTrue(translator.load(str(QM_FILE)))
        for ctx, src, comment, trans, _kind in _messages():
            with self.subTest(source=src):
                self.assertEqual(translator.translate(ctx, src, comment), trans, "run tools/update-translations.sh")


class TestLocaleFormatting(unittest.TestCase):
    def tearDown(self) -> None:
        i18n.set_currency("")
        QLocale.setDefault(QLocale.system())

    def test_english_us(self) -> None:
        QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
        self.assertEqual(i18n.money(-1234.5), "-$1,234.50")
        self.assertEqual(i18n.date_format(), "%m/%d/%Y")
        self.assertEqual(i18n.format_date(datetime.date(2026, 11, 22)), "11/22/2026")
        self.assertEqual(i18n.parse_date("11/22/2026"), datetime.date(2026, 11, 22))
        self.assertEqual(i18n.parse_date("2026-11-22"), datetime.date(2026, 11, 22))
        self.assertEqual(i18n.month_name(3), "March")

    def test_brazilian_portuguese(self) -> None:
        QLocale.setDefault(QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil))
        self.assertEqual(i18n.money(1234.5).replace(" ", " "), "R$ 1.234,50")
        self.assertEqual(i18n.date_format(), "%d/%m/%Y")
        self.assertEqual(i18n.parse_datetime("22/11/2026 14:30"), datetime.datetime(2026, 11, 22, 14, 30))
        self.assertEqual(i18n.month_name(3), "Março")

    def test_chosen_currency_overrides_locale(self) -> None:
        QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
        i18n.set_currency("EUR")
        self.assertEqual(i18n.currency_code(), "EUR")
        self.assertIn("€", i18n.money(10))


if __name__ == "__main__":
    unittest.main()
