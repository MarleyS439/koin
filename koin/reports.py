"""Exportação de relatórios financeiros em CSV, Planilha (.xlsx) e PDF analítico."""

from __future__ import annotations

import csv
import datetime
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from PySide6.QtCore import QLocale, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPageSize, QPainter, QPdfWriter, QPen

from .analytics import filter_records_by_period
from .i18n import currency_code, format_datetime, money, number, tr
from .oinkoin_format import OinkoinLedger


def _brl(v: float) -> str:
    return money(v)


def _headers() -> list[str]:
    return [
        tr("ID"),
        tr("Date"),
        tr("Type"),
        tr("Title"),
        tr("Category"),
        tr("Wallet"),
        tr("Destination"),
        tr("Amount"),
        tr("Tags"),
        tr("Description"),
    ]


def _row_values(r: dict[str, Any], amount: Any) -> list[Any]:
    return [r["id"], r["date"], r["kind_label"], r["title"], r["category"], r["wallet"], r["dest"], amount, r["tags"], r["description"]]


def _prepare_rows(
    ledger: OinkoinLedger,
    days: int | None = None,
    start_date: str = "",
    end_date: str = "",
    wallet_id: int | None = None,
) -> tuple[list[dict[str, Any]], str]:
    excl_ids = ledger.excluded_wallet_ids() if (wallet_id is None or wallet_id < 0) else set()
    filtered, period_label = filter_records_by_period(
        ledger.records,
        days=days,
        start_date=start_date,
        end_date=end_date,
        wallet_id=wallet_id,
        excluded_wallet_ids=excl_ids,
    )
    wmap = ledger.wallet_map()
    if wallet_id is not None and wallet_id >= 0:
        wname_scope = str(wmap.get(wallet_id, {}).get("name") or tr("Wallet {id}", id=wallet_id))
        period_label = tr("Account: {name} • {period}", name=wname_scope, period=period_label)
    tmap = ledger.tags_by_record()
    rows: list[dict[str, Any]] = []
    for r in sorted(filtered, key=lambda x: int(x.get("datetime") or 0), reverse=True):
        is_tr = r.get("transfer_wallet_id") is not None
        val = float(r.get("value") or 0.0)
        ctype = r.get("category_type")
        kind = "transfer" if is_tr else ("income" if (ctype == 1 or val > 0) else "expense")
        kind_label = {"transfer": tr("Transfer"), "income": tr("Income"), "expense": tr("Expense")}[kind]
        wid = int(r.get("wallet_id") or 0)
        twid = int(r["transfer_wallet_id"]) if is_tr else -1
        dt = datetime.datetime.fromtimestamp(int(r.get("datetime") or 0) / 1000.0)
        rows.append(
            {
                "id": int(r.get("id") or 0),
                "date": format_datetime(dt),
                "kind": kind,
                "kind_label": kind_label,
                "title": str(r.get("title") or ""),
                "category": str(r.get("category_name") or (tr("Transfer") if is_tr else tr("Uncategorized"))),
                "wallet": str(wmap.get(wid, {}).get("name") or tr("Wallet {id}", id=wid)),
                "dest": str(wmap.get(twid, {}).get("name") or "") if is_tr else "",
                "value": round(val, 2),
                "tags": ", ".join(tmap.get(int(r.get("id") or 0), [])),
                "description": str(r.get("description") or ""),
            }
        )
    return rows, period_label


def export_csv(
    ledger: OinkoinLedger,
    path: Path,
    days: int | None = None,
    start_date: str = "",
    end_date: str = "",
    wallet_id: int | None = None,
) -> tuple[int, str]:
    rows, period_label = _prepare_rows(ledger, days=days, start_date=start_date, end_date=end_date, wallet_id=wallet_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    decimal_point = QLocale().decimalPoint() or "."
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(_headers())
        for r in rows:
            writer.writerow(_row_values(r, f"{r['value']:.2f}".replace(".", decimal_point)))
    return len(rows), period_label


def _col_letter(idx: int) -> str:
    res = ""
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res = chr(65 + rem) + res
    return res


def _sheet_xml(rows: list[list[Any]]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        "<sheetData>",
    ]
    for r_idx, row in enumerate(rows, start=1):
        lines.append(f'<row r="{r_idx}">')
        for c_idx, val in enumerate(row):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                lines.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                txt = escape(str(val or ""))
                lines.append(f'<c r="{ref}" t="inlineStr"><is><t>{txt}</t></is></c>')
        lines.append("</row>")
    lines.append("</sheetData></worksheet>")
    return "".join(lines)


def export_xlsx(
    ledger: OinkoinLedger,
    behavior: dict[str, Any],
    path: Path,
    days: int | None = None,
    start_date: str = "",
    end_date: str = "",
    wallet_id: int | None = None,
) -> tuple[int, str]:
    """Gera planilha Excel (.xlsx) multi-abas válida sem dependências externas."""
    rows, period_label = _prepare_rows(ledger, days=days, start_date=start_date, end_date=end_date, wallet_id=wallet_id)
    path.parent.mkdir(parents=True, exist_ok=True)

    summary_rows: list[list[Any]] = [
        [tr("Koin report — financial summary"), ""],
        [tr("Period"), period_label],
        [tr("Currency"), currency_code()],
        [tr("Entries in the period"), len(rows)],
        [tr("Current total balance"), round(ledger.total_balance(), 2)],
        [tr("Income in the period"), behavior.get("total_income", 0.0)],
        [tr("Expenses in the period"), behavior.get("total_expense", 0.0)],
        [tr("Net result"), behavior.get("total_net", 0.0)],
        [tr("Savings rate (%)"), behavior.get("overall_savings_rate", 0.0)],
        [tr("Average expense"), behavior.get("avg_ticket", 0.0)],
        [tr("Average daily spending (burn rate)"), behavior.get("daily_burn", 0.0)],
        [],
        [tr("Savings tips"), tr("Estimated savings/month")],
    ]
    for tip in behavior.get("optimization_tips", []):
        summary_rows.append([f"{tip['title']}: {tip['detail']}", tip["impact_monthly"]])

    tx_rows: list[list[Any]] = [_headers()]
    for r in rows:
        tx_rows.append(_row_values(r, r["value"]))

    cat_rows: list[list[Any]] = [[tr("Category"), tr("Total spent"), tr("Count"), tr("Share (%)")]]
    for c in behavior.get("top_categories", []):
        cat_rows.append([c["name"], c["total"], c["count"], c["share"]])

    balances = ledger.wallet_balances()
    wallet_rows: list[list[Any]] = [[tr("ID"), tr("Wallet"), tr("Currency"), tr("Current balance"), tr("Hidden")]]
    for w in ledger.wallets:
        if w.get("is_archived"):
            continue
        wid = int(w["id"])
        wallet_rows.append(
            [wid, w.get("name", ""), w.get("currency") or currency_code(), round(balances.get(wid, 0.0), 2), tr("Yes") if w.get("is_hidden") else tr("No")]
        )

    sheets = [
        (tr("Summary"), summary_rows),
        (tr("Transactions"), tx_rows),
        (tr("Categories"), cat_rows),
        (tr("Wallets"), wallet_rows),
    ]

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        + "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            for i in range(1, len(sheets) + 1)
        )
        + "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
        + "".join(
            f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
            for i, (name, _) in enumerate(sheets, start=1)
        )
        + "</sheets></workbook>"
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(sheets) + 1)
        )
        + "</Relationships>"
    )

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        for i, (_, srows) in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", _sheet_xml(srows))

    return len(rows), period_label


def export_pdf(
    ledger: OinkoinLedger,
    behavior: dict[str, Any],
    forecast: dict[str, Any],
    ollama_analysis: str,
    path: Path,
    days: int | None = None,
    start_date: str = "",
    end_date: str = "",
    wallet_id: int | None = None,
    include_records: bool = True,
) -> tuple[int, str]:
    """Gera relatório PDF analítico multipágina com design moderno, gráficos e tabelas zebradas."""
    rows, period_label = _prepare_rows(ledger, days=days, start_date=start_date, end_date=end_date, wallet_id=wallet_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    if QGuiApplication.instance() is None:
        QGuiApplication(["koin-pdf"])

    writer = QPdfWriter(str(path))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setResolution(150)

    painter = QPainter(writer)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    page_w = writer.width()
    page_h = writer.height()
    margin = 64
    cw = page_w - 2 * margin
    page_num = 1
    y = margin

    def draw_footer() -> None:
        painter.save()
        painter.setPen(QPen(QColor("#d0d7de"), 1))
        painter.drawLine(margin, page_h - 46, margin + cw, page_h - 46)
        painter.setPen(QColor("#6e7781"))
        painter.setFont(QFont("Sans", 8))
        painter.drawText(margin, page_h - 24, tr("Koin • Personal finance for KDE Plasma"))
        painter.drawText(QRectF(margin, page_h - 38, cw, 20), Qt.AlignmentFlag.AlignRight, tr("Page {number}", number=page_num))
        painter.restore()

    def new_page() -> int:
        nonlocal page_num
        draw_footer()
        writer.newPage()
        page_num += 1
        return margin

    def ensure_space(needed: int) -> None:
        nonlocal y
        if y + needed > page_h - 68:
            y = new_page()

    def section_title(title: str) -> None:
        nonlocal y
        ensure_space(48)
        painter.setPen(QColor("#1d99f3"))
        painter.setBrush(QColor("#1d99f3"))
        painter.drawRoundedRect(QRectF(margin, y, 5, 22), 2, 2)
        painter.setPen(QColor("#1f2328"))
        painter.setFont(QFont("Sans", 12, QFont.Weight.Bold))
        painter.drawText(margin + 14, y + 17, title)
        y += 34

    # ---------------- Cabeçalho Executivo ----------------
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#232629"))
    painter.drawRect(QRectF(0, 0, page_w, 132))
    painter.setBrush(QColor("#1d99f3"))
    painter.drawRect(QRectF(0, 126, page_w, 6))

    painter.setPen(QColor("#ffffff"))
    painter.setFont(QFont("Sans", 20, QFont.Weight.Bold))
    painter.drawText(margin, 56, tr("Koin • Financial analysis report"))
    painter.setPen(QColor("#bdc3c7"))
    painter.setFont(QFont("Sans", 9))
    now_s = format_datetime(datetime.datetime.now())
    sub_hdr = painter.fontMetrics().elidedText(
        tr("Period: {period}   •   Entries: {count}   •   Issued: {date}", period=period_label, count=len(rows), date=now_s),
        Qt.TextElideMode.ElideRight,
        int(cw),
    )
    painter.drawText(margin, 94, sub_hdr)
    y = 160

    # ---------------- KPI Cards com faixa superior colorida ----------------
    kpis = [
        (tr("Total balance"), _brl(ledger.total_balance()), "#1d99f3"),
        (tr("Income (period)"), _brl(behavior.get("total_income", 0.0)), "#27ae60"),
        (tr("Expenses (period)"), _brl(behavior.get("total_expense", 0.0)), "#da4453"),
        (tr("Savings rate"), f"{number(behavior.get('overall_savings_rate', 0.0))}%", "#1abc9c"),
    ]
    card_w = (cw - 36) / 4
    for idx, (lbl, val, col) in enumerate(kpis):
        x = margin + idx * (card_w + 12)
        painter.setPen(QPen(QColor("#dfe3e8"), 1))
        painter.setBrush(QColor("#f8fafc"))
        painter.drawRoundedRect(QRectF(x, y, card_w, 88), 8, 8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(col))
        painter.drawRoundedRect(QRectF(x, y, card_w, 6), 3, 3)

        painter.setPen(QColor("#57606a"))
        painter.setFont(QFont("Sans", 8))
        lbl_el = painter.fontMetrics().elidedText(lbl, Qt.TextElideMode.ElideRight, int(card_w - 20))
        painter.drawText(QRectF(x + 10, y + 16, card_w - 20, 20), Qt.AlignmentFlag.AlignVCenter, lbl_el)
        painter.setPen(QColor("#1f2328"))
        painter.setFont(QFont("Sans", 10, QFont.Weight.Bold))
        val_el = painter.fontMetrics().elidedText(val, Qt.TextElideMode.ElideRight, int(card_w - 20))
        painter.drawText(QRectF(x + 10, y + 42, card_w - 20, 34), Qt.AlignmentFlag.AlignVCenter, val_el)
    y += 106

    # Faixa secundária: Fixos vs Variáveis + Burn Rate
    painter.setPen(QPen(QColor("#e1e4e8"), 1))
    painter.setBrush(QColor("#ffffff"))
    painter.drawRoundedRect(QRectF(margin, y, cw, 38), 6, 6)
    painter.setPen(QColor("#24292f"))
    painter.setFont(QFont("Sans", 8))
    sub_info = tr(
        "Fixed expenses: {fixed}   |   Variable expenses: {variable}   |   Burn rate: {burn}/day   |   Average expense: {avg}",
        fixed=_brl(behavior.get("fixed_expense_total", 0)),
        variable=_brl(behavior.get("variable_expense_total", 0)),
        burn=_brl(behavior.get("daily_burn", 0)),
        avg=_brl(behavior.get("avg_ticket", 0)),
    )
    painter.drawText(QRectF(margin + 12, y, cw - 24, 38), Qt.AlignmentFlag.AlignVCenter, sub_info)
    y += 58

    # ---------------- Gráfico de Fluxo Mensal ----------------
    m_series = behavior.get("monthly_series", [])
    if m_series:
        section_title(tr("Monthly trend (income vs. expenses)"))
        ensure_space(195)
        chart_rect = QRectF(margin, y, cw, 175)
        painter.setPen(QPen(QColor("#dfe3e8"), 1))
        painter.setBrush(QColor("#fcfcfd"))
        painter.drawRoundedRect(chart_rect, 8, 8)

        pad_l, pad_r, pad_t, pad_b = 76, 20, 20, 30
        gx0 = margin + pad_l
        gy0 = y + pad_t
        gw = cw - pad_l - pad_r
        gh = 175 - pad_t - pad_b
        max_v = max([100.0] + [max(m["income"], m["expense"]) for m in m_series])

        painter.setFont(QFont("Sans", 7))
        for g in range(5):
            yy = gy0 + (gh * g / 4.0)
            painter.setPen(QPen(QColor("#eaeef2"), 1))
            painter.drawLine(int(gx0), int(yy), int(gx0 + gw), int(yy))
            painter.setPen(QColor("#6e7781"))
            lbl_v = money(int(max_v * (1 - g / 4.0)), 0)
            painter.drawText(QRectF(margin + 6, yy - 8, pad_l - 12, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, lbl_v)

        grp_w = gw / len(m_series)
        bar_w = max(6.0, min(22.0, grp_w * 0.34))
        for idx, m in enumerate(m_series):
            xc = gx0 + grp_w * (idx + 0.5)
            h_inc = (m["income"] / max_v) * gh
            h_exp = (m["expense"] / max_v) * gh
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#27ae60"))
            painter.drawRoundedRect(QRectF(xc - bar_w - 1.5, gy0 + gh - h_inc, bar_w, h_inc), 2, 2)
            painter.setBrush(QColor("#da4453"))
            painter.drawRoundedRect(QRectF(xc + 1.5, gy0 + gh - h_exp, bar_w, h_exp), 2, 2)
            painter.setPen(QColor("#57606a"))
            painter.drawText(QRectF(xc - 20, gy0 + gh + 4, 40, 18), Qt.AlignmentFlag.AlignCenter, m["label"])
        y += 196

    # ---------------- Top Categorias ----------------
    cats = behavior.get("top_categories", [])
    if cats:
        section_title(tr("Spending by category (top 8)"))
        for cat in cats:
            ensure_space(32)
            col = QColor(cat.get("color", "#3daee9"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(col)
            painter.drawEllipse(QRectF(margin, y + 6, 10, 10))
            painter.setPen(QColor("#1f2328"))
            painter.setFont(QFont("Sans", 9))
            cat_lbl = painter.fontMetrics().elidedText(
                f"{cat['name']} ({cat['count']}x)", Qt.TextElideMode.ElideRight, 210
            )
            painter.drawText(QRectF(margin + 18, y, 210, 22), Qt.AlignmentFlag.AlignVCenter, cat_lbl)
            painter.drawText(
                QRectF(margin + cw - 195, y, 195, 22),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{_brl(cat['total'])} ({number(cat['share'])}%)",
            )
            bar_x = margin + 238
            bar_max = max(80, cw - 445)
            painter.setBrush(QColor("#eaeef2"))
            painter.drawRoundedRect(QRectF(bar_x, y + 6, bar_max, 10), 5, 5)
            painter.setBrush(col)
            painter.drawRoundedRect(QRectF(bar_x, y + 6, bar_max * min(1.0, cat["share"] / 100.0), 10), 5, 5)
            y += 28
        y += 12

    # ---------------- Previsão & Dicas de Otimização ----------------
    section_title(tr("Cash forecast ({days} days) and tips", days=forecast.get("days", 90)))
    ensure_space(60)
    painter.setPen(QPen(QColor("#bfe0f7"), 1))
    painter.setBrush(QColor("#f0f7fd"))
    painter.drawRoundedRect(QRectF(margin, y, cw, 44), 6, 6)
    painter.setPen(QColor("#1f2328"))
    painter.setFont(QFont("Sans", 9, QFont.Weight.Bold))
    fc_line = tr(
        "Cautious scenario: {low}    |    Expected scenario: {base}    |    Favorable scenario: {high}",
        low=_brl(forecast.get("projected_conservative", 0)),
        base=_brl(forecast.get("projected_base", 0)),
        high=_brl(forecast.get("projected_optimistic", 0)),
    )
    painter.drawText(QRectF(margin + 14, y, cw - 28, 44), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, fc_line)
    y += 58

    painter.setFont(QFont("Sans", 9))
    for tip in behavior.get("optimization_tips", []):
        tip_txt = "★ " + tr("{title} (+{amount}/month): {detail}", title=tip["title"], amount=_brl(tip["impact_monthly"]), detail=tip["detail"])
        bound = painter.boundingRect(QRectF(margin + 12, 0, cw - 24, 300), Qt.TextFlag.TextWordWrap, tip_txt)
        box_h = max(32, int(bound.height()) + 14)
        ensure_space(box_h + 8)
        painter.setPen(QPen(QColor("#d4edda"), 1))
        painter.setBrush(QColor("#f4fbf6"))
        painter.drawRoundedRect(QRectF(margin, y, cw, box_h), 5, 5)
        painter.setPen(QColor("#1e7e34"))
        painter.drawText(
            QRectF(margin + 12, y + 6, cw - 24, box_h - 12),
            Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
            tip_txt,
        )
        y += box_h + 6

    # ---------------- Análise Ollama (se presente) ----------------
    if ollama_analysis.strip():
        y += 8
        section_title(tr("AI analysis (local Ollama)"))
        painter.setFont(QFont("Sans", 9))
        for para in ollama_analysis.strip().splitlines():
            line = para.strip()
            if not line:
                y += 8
                continue
            bound = painter.boundingRect(QRectF(margin + 10, y, cw - 20, 300), Qt.TextFlag.TextWordWrap, line)
            ensure_space(int(bound.height()) + 10)
            painter.setPen(QColor("#24292f"))
            painter.drawText(QRectF(margin + 10, y, cw - 20, bound.height() + 4), Qt.TextFlag.TextWordWrap, line)
            y += int(bound.height()) + 6

    # ---------------- Tabela Zebrada de Lançamentos ----------------
    if include_records:
        y += 12
        section_title(tr("Transactions in the period (most recent)"))
        ensure_space(40)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#232629"))
        painter.drawRoundedRect(QRectF(margin, y, cw, 26), 4, 4)
        painter.setPen(QColor("#ffffff"))
        painter.setFont(QFont("Sans", 8, QFont.Weight.Bold))
        painter.drawText(margin + 10, y + 17, tr("Date"))
        painter.drawText(margin + 150, y + 17, tr("Type"))
        painter.drawText(margin + 250, y + 17, tr("Title / Category / Wallet"))
        painter.drawText(QRectF(margin + cw - 130, y, 120, 26), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, tr("Amount"))
        y += 28

        painter.setFont(QFont("Sans", 8))
        desc_max_w = max(140, int(cw - 390))
        for idx, r in enumerate(rows[:45]):
            ensure_space(24)
            if idx % 2 == 1:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#f6f8fa"))
                painter.drawRect(QRectF(margin, y, cw, 22))
            painter.setPen(QColor("#24292f"))
            painter.drawText(margin + 10, y + 15, r["date"][:16])
            painter.drawText(margin + 150, y + 15, r["kind_label"])
            desc = f"{r['title'] or r['category']} • {r['wallet']}"
            desc_el = painter.fontMetrics().elidedText(desc, Qt.TextElideMode.ElideRight, desc_max_w)
            painter.drawText(QRectF(margin + 250, y, desc_max_w, 22), Qt.AlignmentFlag.AlignVCenter, desc_el)
            val_col = "#27ae60" if r["kind"] == "income" else ("#1d99f3" if r["kind"] == "transfer" else "#da4453")
            painter.setPen(QColor(val_col))
            painter.drawText(QRectF(margin + cw - 130, y, 120, 22), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, _brl(r["value"]))
            y += 22

    draw_footer()
    painter.end()
    return len(rows), period_label
