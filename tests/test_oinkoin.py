"""Testes unitários e de compatibilidade com backups do Oinkoin."""

import tempfile
import time
import unittest
from pathlib import Path

from koin.analytics import analyze_behavior, build_calendar_month, filter_records_by_period, forecast_cashflow, simulate_investment
from koin.notifications import build_daily_tip, due_schedules_summary
from koin.oinkoin_format import (
    DEFAULT_BACKUP_DIR,
    OinkoinLedger,
    ScheduledItem,
    argb_str_to_hex,
    find_latest_oinkoin_backup,
    parse_csv_transactions,
)
from koin.ollama_service import _model_priority
from koin.reports import export_csv, export_pdf, export_xlsx


class TestOinkoinAndAnalytics(unittest.TestCase):
    def test_argb_conversion(self) -> None:
        self.assertEqual(argb_str_to_hex("255:61:174:233"), "#3daee9")
        self.assertEqual(argb_str_to_hex(None, "#000000"), "#000000")

    def test_ledger_transactions_transfers_and_roundtrip(self) -> None:
        ledger = OinkoinLedger.empty()
        ledger.wallets.append(
            {
                "id": 2,
                "name": "Poupança",
                "color": "255:102:187:106",
                "icon": 62805,
                "icon_emoji": None,
                "initial_amount": 0.0,
                "is_archived": 0,
                "is_hidden": 0,
                "is_default": 0,
                "is_predefined": 0,
                "sort_order": 1,
                "currency": "BRL",
                "profile_id": 1,
            }
        )
        now_ms = int(time.time() * 1000)
        ledger.add_record("income", 3000.0, 1, "Salário", "Salário", datetime_ms=now_ms - 86400_000)
        ledger.add_record("expense", 500.0, 1, "Mercado", "Alimentação", datetime_ms=now_ms - 43200_000, tags=["casa"])
        ledger.add_record("transfer", 1000.0, 1, "Reserva", transfer_wallet_id=2, datetime_ms=now_ms)

        bals = ledger.wallet_balances()
        self.assertAlmostEqual(bals[1], 1500.0)
        self.assertAlmostEqual(bals[2], 1000.0)
        self.assertAlmostEqual(ledger.total_balance(), 2500.0)

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test_obackup.json"
            ledger.save_oinkoin_backup(p)
            reloaded = OinkoinLedger.from_file(p)
            self.assertEqual(len(reloaded.records), 3)
            self.assertAlmostEqual(reloaded.total_balance(), 2500.0)

    def test_behavior_forecast_and_investment(self) -> None:
        ledger = OinkoinLedger.empty()
        base_ms = int(time.time() * 1000)
        for m in range(3):
            ts = base_ms - m * 30 * 86_400_000
            ledger.add_record("income", 4000.0, 1, "Salário", "Salário", datetime_ms=ts)
            ledger.add_record("expense", 1200.0, 1, "Aluguel", "Moradia", datetime_ms=ts)

        beh = analyze_behavior(ledger, now_ms=base_ms)
        self.assertGreater(beh["overall_savings_rate"], 60.0)
        self.assertEqual(beh["recurring_detected"][0]["title"], "Aluguel")

        ledger.schedules.append(
            ScheduledItem(
                id=1,
                title="Internet",
                value=-100.0,
                next_datetime_ms=base_ms + 5 * 86_400_000,
                wallet_id=1,
                category_name="Contas",
                category_type=0,
                frequency="monthly",
            )
        )
        fc = forecast_cashflow(ledger, days=60, now_ms=base_ms)
        self.assertLess(fc["scheduled_impact"], 0.0)
        self.assertGreater(len(fc["points"]), 2)

        inv = simulate_investment(1000.0, 500.0, 12.0, 5, 4.5)
        self.assertGreater(inv["final_gross"], inv["total_invested"])
        self.assertGreater(inv["final_real"], 0.0)

    def test_real_oinkoin_backup_readable_if_present(self) -> None:
        latest = find_latest_oinkoin_backup(DEFAULT_BACKUP_DIR)
        if latest is None:
            self.skipTest("Backup Oinkoin não presente")
        ledger = OinkoinLedger.from_file(latest)
        self.assertGreater(len(ledger.records), 0)
        beh = analyze_behavior(ledger)
        self.assertIn("monthly_series", beh)

    def test_csv_paste_and_report_exports(self) -> None:
        csv_raw = (
            "Data;Título;Valor;Tipo;Categoria\n"
            "10/11/2026;Mercado;-R$ 150,40;saida;Alimentação\n"
            "12/11/2026;Freela;1.200,00;entrada;Salário\n"
            "13/11/2026;Reserva;-300,00;transferencia;\n"
        )
        parsed = parse_csv_transactions(csv_raw)
        self.assertEqual(len(parsed), 3)
        self.assertEqual(parsed[0]["kind"], "expense")
        self.assertAlmostEqual(parsed[0]["amount"], 150.40)
        self.assertEqual(parsed[1]["kind"], "income")
        self.assertAlmostEqual(parsed[1]["amount"], 1200.00)
        self.assertEqual(parsed[2]["kind"], "transfer")

        ledger = OinkoinLedger.empty()
        ledger.add_record("income", 2000.0, 1, "Salário", "Salário")
        ledger.add_record("expense", 150.0, 1, "Mercado", "Alimentação")
        beh = analyze_behavior(ledger)
        fc = forecast_cashflow(ledger, days=30)

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            cnt_csv, _ = export_csv(ledger, t / "rel.csv", days=30)
            self.assertEqual(cnt_csv, 2)
            self.assertTrue((t / "rel.csv").is_file())

            cnt_xlsx, _ = export_xlsx(ledger, beh, t / "rel.xlsx", days=30)
            self.assertEqual(cnt_xlsx, 2)
            import zipfile
            with zipfile.ZipFile(t / "rel.xlsx", "r") as zf:
                self.assertIn("xl/worksheets/sheet1.xml", zf.namelist())
                self.assertIn("xl/worksheets/sheet4.xml", zf.namelist())

            cnt_pdf, _ = export_pdf(ledger, beh, fc, "Resumo IA teste", t / "rel.pdf", days=30)
            self.assertEqual(cnt_pdf, 2)
            pdf_bytes = (t / "rel.pdf").read_bytes()
            self.assertTrue(pdf_bytes.startswith(b"%PDF-"))

    def test_period_filter_and_notifications(self) -> None:
        ledger = OinkoinLedger.empty()
        now_ms = int(time.time() * 1000)
        ledger.add_record("expense", 50.0, 1, "Recente", datetime_ms=now_ms - 2 * 86_400_000)
        ledger.add_record("expense", 90.0, 1, "Antigo", datetime_ms=now_ms - 45 * 86_400_000)
        f7, _ = filter_records_by_period(ledger.records, days=7, now_ms=now_ms)
        self.assertEqual(len(f7), 1)
        f60, _ = filter_records_by_period(ledger.records, days=60, now_ms=now_ms)
        self.assertEqual(len(f60), 2)

        sched = [ScheduledItem(id=1, title="Luz", value=-120.0, next_datetime_ms=now_ms - 86_400_000, wallet_id=1)]
        cnt, _ = due_schedules_summary(sched)
        self.assertEqual(cnt, 1)
        beh = analyze_behavior(ledger, now_ms=now_ms)
        for slot in ("morning", "afternoon", "night"):
            title, body = build_daily_tip(beh, slot, sched)
            self.assertTrue(title and body)

    def test_fixed_vs_variable_edit_calendar_and_ollama_priority(self) -> None:
        ledger = OinkoinLedger.empty()
        ledger.add_category("Educação", 0, classification="fixed")
        now_ms = int(time.time() * 1000)
        ledger.add_record("expense", 1500.0, 1, "Faculdade", "Educação", datetime_ms=now_ms, description="Mensalidade", tags=["estudo"])
        r2 = ledger.add_record("expense", 400.0, 1, "Delivery", "Alimentação", datetime_ms=now_ms)

        ok = ledger.update_record(int(r2["id"]), "expense", 450.0, 1, "Delivery Pizza", "Alimentação", description="Fim de semana", tags=["lazer"])
        self.assertTrue(ok)
        self.assertIn("lazer", ledger.all_tags())

        beh = analyze_behavior(ledger, days=-2, now_ms=now_ms)
        self.assertAlmostEqual(beh["fixed_expense_total"], 1500.0)
        self.assertAlmostEqual(beh["unclassified_expense_total"], 450.0)
        self.assertAlmostEqual(beh["variable_expense_total"], 0.0)
        # Dicas não devem sugerir cortar Faculdade (Fixo) nem Delivery (Não classificado)
        self.assertEqual(beh["optimization_tips"], [])
        ledger.set_category_classification("Alimentação", 0, "variable")
        beh2 = analyze_behavior(ledger, days=-2, now_ms=now_ms)
        self.assertAlmostEqual(beh2["variable_expense_total"], 450.0)
        self.assertTrue(any("Alimentação" in t["title"] for t in beh2["optimization_tips"]))

        import datetime
        today = datetime.date.today()
        cal = build_calendar_month(ledger, today.year, today.month)
        self.assertEqual(len(cal["cells"]) % 7, 0)

        ordered = sorted(["moondream:latest", "llama3.2:latest", "qwen2.5:3b-instruct"], key=_model_priority)
        self.assertNotEqual(ordered[0], "moondream:latest")

    def test_monthly_series_heatmap_suggestions_and_pdf_option(self) -> None:
        import datetime
        from koin.backend import KoinkBackend

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            backend = KoinkBackend(data_dir=tdir)
            backend._ledger = OinkoinLedger.empty()
            now = datetime.datetime.now()
            prev_month = (now.replace(day=1) - datetime.timedelta(days=5))
            backend._ledger.add_record("expense", 200.0, 1, "Supermercado", "Alimentação", datetime_ms=int(prev_month.timestamp() * 1000))
            backend._ledger.add_record("expense", 350.0, 1, "Supermercado", "Alimentação", datetime_ms=int(now.timestamp() * 1000))
            backend._ledger.add_record("income", 1000.0, 1, "Salário", "Salário", datetime_ms=int(now.timestamp() * 1000))
            backend._recompute_all()

            # Mesmo em 'Mês Atual' (-2), monthly_series traz meses anteriores
            self.assertGreaterEqual(len(backend.behavior["monthly_series"]), 2)

            # Sugestão de títulos ordena por frequência/recência
            sugs = backend.suggestTitles("super", "expense")
            self.assertEqual(len(sugs), 1)
            self.assertEqual(sugs[0]["title"], "Supermercado")
            self.assertEqual(sugs[0]["category"], "Alimentação")

            # Heatmap do calendário calcula intensidade
            cal = build_calendar_month(backend._ledger, now.year, now.month)
            self.assertAlmostEqual(cal["max_day_expense"], 350.0)
            today_cell = next(c for c in cal["cells"] if c["day"] == now.day)
            self.assertAlmostEqual(today_cell["expense_intensity"], 1.0)

            # PDF sem tabela de lançamentos
            pdf_no_rec = tdir / "resumo.pdf"
            cnt, _ = export_pdf(
                backend._ledger,
                backend.behavior,
                backend.forecast,
                "",
                pdf_no_rec,
                days=-2,
                include_records=False,
            )
            self.assertGreaterEqual(cnt, 1)
            self.assertTrue(pdf_no_rec.read_bytes().startswith(b"%PDF-"))

    def test_excluded_benefit_wallet_does_not_affect_reports_or_savings(self) -> None:
        ledger = OinkoinLedger.empty()
        w_vt = ledger.add_wallet("Bilhete Único", initial_amount=100.0, exclude_from_reports=True)
        now_ms = int(time.time() * 1000)

        ledger.add_record("income", 1000.0, 1, "Salário", "Salário", datetime_ms=now_ms)
        ledger.add_record("expense", 200.0, 1, "Mercado", "Alimentação", datetime_ms=now_ms)
        # Gasto alto no VT não deve derrubar a taxa de poupança nem entrar no saldo consolidado
        ledger.add_record("expense", 5000.0, int(w_vt["id"]), "Passagens", "Transporte", datetime_ms=now_ms)

        self.assertAlmostEqual(ledger.total_balance(), 800.0)
        beh = analyze_behavior(ledger, days=-2, now_ms=now_ms)
        self.assertAlmostEqual(beh["total_expense"], 200.0)
        self.assertAlmostEqual(beh["overall_savings_rate"], 80.0)

        # Quando olhamos o extrato específico da conta VT, os gastos dela aparecem normalmente
        beh_vt = analyze_behavior(ledger, days=-2, now_ms=now_ms, wallet_id=int(w_vt["id"]))
        self.assertAlmostEqual(beh_vt["total_expense"], 5000.0)

    def test_category_classification_direct_on_category(self) -> None:
        ledger = OinkoinLedger.empty()
        ledger.add_category("Telefonia", 0, classification="fixed")
        ledger.set_category_classification("Alimentação", 0, "variable")

        now_ms = int(time.time() * 1000)
        r_tel = ledger.add_record("expense", 100.0, 1, "Plano Celular", "Telefonia", datetime_ms=now_ms)
        r_food = ledger.add_record("expense", 80.0, 1, "Almoço", "Alimentação", datetime_ms=now_ms)

        self.assertEqual(ledger.get_record_classification(r_tel), "fixed")
        self.assertEqual(ledger.get_record_classification(r_food), "variable")

        beh = analyze_behavior(ledger, days=-2, now_ms=now_ms)
        self.assertAlmostEqual(beh["fixed_expense_total"], 100.0)
        self.assertAlmostEqual(beh["variable_expense_total"], 80.0)
        self.assertAlmostEqual(beh["unclassified_expense_total"], 0.0)

        # Exportação Oinkoin limpa o campo extra 'classification'
        oink = ledger.to_oinkoin_dict()
        self.assertTrue(all("classification" not in c for c in oink["categories"]))
        self.assertTrue(all("classification" not in r for r in oink["records"]))


if __name__ == "__main__":
    unittest.main()
