"""Motor de análise comportamental, inteligência de dados, previsões e investimentos."""

from __future__ import annotations

import calendar
import datetime
import math
import time
from collections import defaultdict
from typing import Any

from .i18n import day_month_format, format_date, money, month_name, month_year, number, parse_date, tr, weekday_name
from .oinkoin_format import OinkoinLedger, ScheduledItem, argb_str_to_hex


def _kind_label(kind: str) -> str:
    return {"income": tr("Income"), "expense": tr("Expense"), "transfer": tr("Transfer")}.get(kind, kind)


def _dt_from_ms(ms: int) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(ms / 1000.0)


def _parse_date_opt(s: str) -> datetime.date | None:
    return parse_date(s)


def filter_records_by_period(
    records: list[dict[str, Any]],
    days: int | None = None,
    start_date: str = "",
    end_date: str = "",
    now_ms: int | None = None,
    wallet_id: int | None = None,
    excluded_wallet_ids: set[int] | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Filtra registros por Mês Atual (-2), 7/14/30/60/90 dias, período customizado ou todo histórico (-1)."""
    base_records = records
    if wallet_id is not None and wallet_id >= 0:
        base_records = [
            r for r in records
            if int(r.get("wallet_id") or -1) == wallet_id
            or int(r.get("transfer_wallet_id") or -1) == wallet_id
        ]
    elif excluded_wallet_ids:
        base_records = [
            r for r in records
            if int(r.get("wallet_id") or -1) not in excluded_wallet_ids
        ]

    sd = _parse_date_opt(start_date)
    ed = _parse_date_opt(end_date)
    if sd and ed:
        if sd > ed:
            sd, ed = ed, sd
        s_ms = int(datetime.datetime.combine(sd, datetime.time.min).timestamp() * 1000)
        e_ms = int(datetime.datetime.combine(ed, datetime.time.max).timestamp() * 1000)
        filtered = [r for r in base_records if s_ms <= int(r.get("datetime") or 0) <= e_ms]
        return filtered, tr("{start} to {end}", start=format_date(sd), end=format_date(ed))

    if days == -2:
        now_dt = _dt_from_ms(now_ms) if now_ms is not None else datetime.datetime.now()
        first_day = now_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        last_dom = calendar.monthrange(now_dt.year, now_dt.month)[1]
        last_day = now_dt.replace(day=last_dom, hour=23, minute=59, second=59, microsecond=999000)
        s_ms = int(first_day.timestamp() * 1000)
        e_ms = int(last_day.timestamp() * 1000)
        filtered = [r for r in base_records if s_ms <= int(r.get("datetime") or 0) <= e_ms]
        return filtered, tr("This month ({month})", month=f"{month_name(now_dt.month)} {now_dt.year}")

    if days is not None and days > 0:
        latest = max((int(r.get("datetime") or 0) for r in base_records), default=0)
        anchor = now_ms if now_ms is not None else max(int(time.time() * 1000), latest)
        cutoff = anchor - days * 86_400_000
        filtered = [r for r in base_records if cutoff <= int(r.get("datetime") or 0) <= anchor]
        return filtered, tr("Last {days} days", days=days)

    return list(base_records), tr("All history")


def advance_schedule_ms(ms: int, frequency: str) -> int | None:
    """Avança um timestamp em ms para a próxima ocorrência da recorrência."""
    dt = _dt_from_ms(ms)
    freq = frequency.lower()
    if freq == "once":
        return None
    if freq == "weekly":
        nxt = dt + datetime.timedelta(days=7)
    elif freq == "biweekly":
        nxt = dt + datetime.timedelta(days=14)
    elif freq == "yearly":
        year = dt.year + 1
        day = min(dt.day, calendar.monthrange(year, dt.month)[1])
        nxt = dt.replace(year=year, day=day)
    else:
        month = dt.month + 1
        year = dt.year + (month - 1) // 12
        month = ((month - 1) % 12) + 1
        day = min(dt.day, calendar.monthrange(year, month)[1])
        nxt = dt.replace(year=year, month=month, day=day)
    return int(nxt.timestamp() * 1000)


def analyze_behavior(
    ledger: OinkoinLedger,
    days: int | None = None,
    start_date: str = "",
    end_date: str = "",
    now_ms: int | None = None,
    wallet_id: int | None = None,
) -> dict[str, Any]:
    """Analisa comportamento financeiro detalhado, fixos vs variáveis e dicas de otimização."""
    excl_ids = ledger.excluded_wallet_ids() if (wallet_id is None or wallet_id < 0) else set()
    records, period_label = filter_records_by_period(
        ledger.records,
        days=days,
        start_date=start_date,
        end_date=end_date,
        now_ms=now_ms,
        wallet_id=wallet_id,
        excluded_wallet_ids=excl_ids,
    )
    cat_colors = {
        c.get("name"): argb_str_to_hex(c.get("color"))
        for c in ledger.categories
        if c.get("name")
    }

    monthly: dict[str, dict[str, float]] = defaultdict(lambda: {"income": 0.0, "expense": 0.0})
    cat_totals: dict[str, float] = defaultdict(float)
    cat_counts: dict[str, int] = defaultdict(int)
    weekday_totals = [0.0] * 7
    weekday_counts = [0] * 7
    title_months: dict[str, set[str]] = defaultdict(set)
    title_values: dict[str, list[float]] = defaultdict(list)

    total_income = 0.0
    total_expense = 0.0
    fixed_expense_total = 0.0
    variable_expense_total = 0.0
    unclassified_expense_total = 0.0
    fixed_income_total = 0.0
    variable_income_total = 0.0
    variable_cat_totals: dict[str, float] = defaultdict(float)
    cat_baseline: dict[str, list[float]] = defaultdict(list)
    period_expenses_for_anomaly: list[dict[str, Any]] = []
    expense_values: list[float] = []
    micro_count = 0
    micro_total = 0.0
    weekend_total = 0.0
    max_expense: dict[str, Any] | None = None
    latest_ts = 0
    earliest_ts = 0

    excl_ids = ledger.excluded_wallet_ids()
    for r in ledger.records:
        if r.get("transfer_wallet_id") is not None:
            continue
        if int(r.get("wallet_id") or -1) in excl_ids:
            continue
        val = float(r.get("value") or 0.0)
        if r.get("category_type") == 0 or val < 0:
            cat_baseline[str(r.get("category_name") or tr("Uncategorized"))].append(abs(val))

    for r in records:
        ts = int(r.get("datetime") or 0)
        if ts > latest_ts:
            latest_ts = ts
        if earliest_ts == 0 or (ts > 0 and ts < earliest_ts):
            earliest_ts = ts
        dt = _dt_from_ms(ts)
        ym = dt.strftime("%Y-%m")
        val = float(r.get("value") or 0.0)
        rid = int(r.get("id") or 0)
        cls = ledger.get_record_classification(r)
        if r.get("transfer_wallet_id") is not None:
            continue

        ctype = r.get("category_type")
        if ctype == 1 or (ctype is None and val > 0):
            amt = abs(val)
            monthly[ym]["income"] += amt
            total_income += amt
            if cls == "fixed":
                fixed_income_total += amt
            elif cls == "variable":
                variable_income_total += amt
        elif ctype == 0 or val < 0:
            amt = abs(val)
            monthly[ym]["expense"] += amt
            total_expense += amt
            expense_values.append(amt)
            if cls == "fixed":
                fixed_expense_total += amt
            elif cls == "variable":
                variable_expense_total += amt
            else:
                unclassified_expense_total += amt

            if amt <= 30.0 and cls != "fixed":
                micro_count += 1
                micro_total += amt

            cat = str(r.get("category_name") or tr("Uncategorized"))
            cat_totals[cat] += amt
            cat_counts[cat] += 1
            if cls == "variable":
                variable_cat_totals[cat] += amt
            period_expenses_for_anomaly.append(
                {
                    "id": rid,
                    "title": str(r.get("title") or cat),
                    "category": cat,
                    "amount": amt,
                    "date": format_date(dt),
                    "cls": cls,
                }
            )

            wd = dt.weekday()
            weekday_totals[wd] += amt
            weekday_counts[wd] += 1
            if wd >= 5:
                weekend_total += amt

            title_key = str(r.get("title") or "").strip().lower()
            if title_key:
                title_months[title_key].add(ym)
                title_values[title_key].append(amt)

            if max_expense is None or amt > max_expense["amount"]:
                max_expense = {
                    "title": str(r.get("title") or cat),
                    "amount": amt,
                    "category": cat,
                    "date": format_date(dt),
                }

    # Série mensal: usa até 12 meses de histórico (respeitando carteira selecionada, mas sem travar em 1 mês quando 'Mês Atual' está ativo)
    monthly_all: dict[str, dict[str, float]] = defaultdict(lambda: {"income": 0.0, "expense": 0.0})
    scope_records = ledger.records
    if wallet_id is not None and wallet_id >= 0:
        scope_records = [
            r for r in ledger.records
            if int(r.get("wallet_id") or -1) == wallet_id
            or int(r.get("transfer_wallet_id") or -1) == wallet_id
        ]
    for r in scope_records:
        if r.get("transfer_wallet_id") is not None:
            continue
        if int(r.get("wallet_id") or -1) in excl_ids:
            continue
        ts = int(r.get("datetime") or 0)
        ym = _dt_from_ms(ts).strftime("%Y-%m")
        val = float(r.get("value") or 0.0)
        ctype = r.get("category_type")
        if ctype == 1 or (ctype is None and val > 0):
            monthly_all[ym]["income"] += abs(val)
        elif ctype == 0 or val < 0:
            monthly_all[ym]["expense"] += abs(val)

    sorted_months = sorted(monthly_all.keys())[-12:]
    monthly_series: list[dict[str, Any]] = []
    for ym in sorted_months:
        inc = monthly_all[ym]["income"]
        exp = monthly_all[ym]["expense"]
        net = inc - exp
        rate = ((inc - exp) / inc * 100.0) if inc > 0 else 0.0
        monthly_series.append(
            {
                "month": ym,
                "label": f"{month_name(int(ym[5:7]), short=True).rstrip('.')}/{ym[2:4]}",
                "income": round(inc, 2),
                "expense": round(exp, 2),
                "net": round(net, 2),
                "savings_rate": round(rate, 1),
            }
        )

    ref_dt = _dt_from_ms(now_ms if now_ms is not None else (latest_ts or int(time.time() * 1000)))
    ref_ym = ref_dt.strftime("%Y-%m")
    ref_inc = monthly[ref_ym]["income"]
    ref_exp = monthly[ref_ym]["expense"]
    ref_rate = ((ref_inc - ref_exp) / ref_inc * 100.0) if ref_inc > 0 else 0.0

    ref_cat_totals: dict[str, float] = defaultdict(float)
    for r in records:
        if r.get("transfer_wallet_id") is not None:
            continue
        val = float(r.get("value") or 0.0)
        if r.get("category_type") == 0 or val < 0:
            if _dt_from_ms(int(r.get("datetime") or 0)).strftime("%Y-%m") == ref_ym:
                ref_cat_totals[str(r.get("category_name") or tr("Uncategorized"))] += abs(val)

    top_categories: list[dict[str, Any]] = []
    for cat, tot in sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)[:8]:
        share = (tot / total_expense * 100.0) if total_expense > 0 else 0.0
        top_categories.append(
            {
                "name": cat,
                "total": round(tot, 2),
                "ref_month_total": round(ref_cat_totals.get(cat, 0.0), 2),
                "count": cat_counts[cat],
                "share": round(share, 1),
                "color": cat_colors.get(cat, "#3daee9"),
            }
        )

    weekday_pattern = [
        {
            "day": weekday_name(i),
            "total": round(weekday_totals[i], 2),
            "count": weekday_counts[i],
            "avg": round(weekday_totals[i] / weekday_counts[i], 2) if weekday_counts[i] else 0.0,
        }
        for i in range(7)
    ]

    recurring_detected: list[dict[str, Any]] = []
    recurring_monthly_sum = 0.0
    for tkey, months_set in title_months.items():
        if len(months_set) >= 3:
            vals = title_values[tkey]
            avg_v = sum(vals) / len(vals)
            recurring_monthly_sum += avg_v
            recurring_detected.append(
                {
                    "title": tkey.title(),
                    "months": len(months_set),
                    "avg_amount": round(avg_v, 2),
                }
            )
    recurring_detected.sort(key=lambda x: x["months"], reverse=True)

    num_months = max(1, len(monthly))
    span_days = max(1, int((latest_ts - earliest_ts) / 86_400_000) + 1) if latest_ts > earliest_ts else 30
    avg_monthly_income = total_income / num_months
    avg_monthly_expense = total_expense / num_months
    avg_monthly_surplus = avg_monthly_income - avg_monthly_expense
    raw_savings_rate = ((total_income - total_expense) / total_income * 100.0) if total_income > 0 else 0.0
    # Evita porcentagens bizarras (ex: -4900%) quando a receita registrada ainda é mínima
    overall_savings_rate = max(-100.0, min(100.0, raw_savings_rate))
    avg_ticket = (sum(expense_values) / len(expense_values)) if expense_values else 0.0
    daily_burn = total_expense / span_days
    weekend_share = (weekend_total / total_expense * 100.0) if total_expense > 0 else 0.0
    micro_share = (micro_total / total_expense * 100.0) if total_expense > 0 else 0.0

    bal = ledger.total_balance()
    daily_net = (total_income - total_expense) / span_days
    runway_days = int(bal / abs(daily_net)) if daily_net < -0.01 and bal > 0 and len(expense_values) >= 5 else -1

    # Insights e dicas práticas de otimização (protegidos contra amostra pequena / dados ruins)
    insights: list[str] = []
    optimization_tips: list[dict[str, Any]] = []
    has_enough_data = len(expense_values) >= 5 and total_expense >= 50.0

    if not has_enough_data:
        insights.append(
            tr(
                "Small sample in the period '{period}' ({count} expenses). "
                "Keep recording for more reliable analyses and forecasts.",
                period=period_label,
                count=len(expense_values),
            )
        )
    elif overall_savings_rate >= 20:
        insights.append(tr("Healthy savings rate ({rate}%) in the period '{period}'.", rate=number(overall_savings_rate), period=period_label))
    elif overall_savings_rate > 0:
        insights.append(tr("Positive savings rate ({rate}%), below the recommended 20% target.", rate=number(overall_savings_rate)))
    elif total_income > 0:
        if raw_savings_rate < -100.0:
            insights.append(tr("Warning: expenses are far above the income recorded in '{period}'.", period=period_label))
        else:
            insights.append(tr("Warning: expenses exceed income in '{period}' (rate {rate}%).", period=period_label, rate=number(overall_savings_rate)))

    if 0 < runway_days <= 3650:
        insights.append(tr("At the current net deficit, your balance would last about {days} days.", days=runway_days))

    # Dicas focam APENAS em gastos variáveis e exigem amostra mínima confiável
    var_sorted = sorted(variable_cat_totals.items(), key=lambda x: x[1], reverse=True)
    if top_categories and has_enough_data:
        top1 = top_categories[0]
        insights.append(tr("Largest spending category: '{name}' ({share}% of expenses).", name=top1["name"], share=number(top1["share"])))

    if var_sorted:
        v1_name, v1_tot = var_sorted[0]
        v1_share = (v1_tot / total_expense * 100.0) if total_expense > 0 else 0.0
        save_15 = round((v1_tot / num_months) * 0.15, 2)
        if save_15 >= 10:
            optimization_tips.append(
                {
                    "title": tr("Cut {name} by 15% (variable)", name=v1_name),
                    "impact_monthly": save_15,
                    "detail": tr(
                        "Largest variable expense ({share}%). A 15% cut frees ~{amount}/month without touching fixed costs.",
                        share=number(v1_share),
                        amount=money(save_15),
                    ),
                }
            )

    if len(var_sorted) >= 2 and has_enough_data:
        v2_name, v2_tot = var_sorted[1]
        v2_share = (v2_tot / total_expense * 100.0) if total_expense > 0 else 0.0
        save_10 = round((v2_tot / num_months) * 0.10, 2)
        if save_10 >= 10:
            optimization_tips.append(
                {
                    "title": tr("Spending cap for {name} (variable)", name=v2_name),
                    "impact_monthly": save_10,
                    "detail": tr(
                        "Second largest variable category ({share}%). Limiting it by 10% saves ~{amount}/month.",
                        share=number(v2_share),
                        amount=money(save_10),
                    ),
                }
            )

    if has_enough_data and micro_count >= 5 and micro_share >= 8.0:
        micro_save = round((micro_total / num_months) * 0.25, 2)
        optimization_tips.append(
            {
                "title": tr("Keep small purchases in check (≤ {limit})", limit=money(30, 0)),
                "impact_monthly": micro_save,
                "detail": tr(
                    "{count} small purchases add up to {total} ({share}%). Cutting them by 25% saves ~{amount}/month.",
                    count=micro_count,
                    total=money(micro_total),
                    share=number(micro_share),
                    amount=money(micro_save),
                ),
            }
        )

    if has_enough_data and weekend_share >= 35.0 and len(expense_values) >= 6:
        wk_save = round((weekend_total / num_months) * 0.15, 2)
        if wk_save >= 10:
            optimization_tips.append(
                {
                    "title": tr("Plan weekend spending"),
                    "impact_monthly": wk_save,
                    "detail": tr(
                        "{share}% of expenses happen on Saturday/Sunday. Budgeting leisure before the weekend could save ~{amount}/month.",
                        share=number(weekend_share),
                        amount=money(wk_save),
                    ),
                }
            )

    peak_wd = max(weekday_pattern, key=lambda x: x["total"])
    if peak_wd["total"] > 0 and has_enough_data:
        insights.append(tr("Weekly spending peak on {day} (average {amount} per entry).", day=peak_wd["day"], amount=money(peak_wd["avg"])))

    if recurring_detected:
        insights.append(
            tr(
                "{count} recurring expenses detected (~{amount}/month committed).",
                count=len(recurring_detected),
                amount=money(recurring_monthly_sum),
            )
        )

    # Detecção robusta de anomalias usando mediana (evita distorção por outliers/dados ruins)
    anomalies: list[dict[str, Any]] = []
    for item in period_expenses_for_anomaly:
        if item["cls"] == "fixed" or item["amount"] < 30.0:
            continue
        vals = sorted(cat_baseline.get(item["category"], []))
        if len(vals) < 5:
            continue
        mid = len(vals) // 2
        median_v = vals[mid] if len(vals) % 2 == 1 else (vals[mid - 1] + vals[mid]) / 2.0
        if median_v < 5.0:
            continue
        ratio = item["amount"] / median_v
        if ratio >= 2.5 and (item["amount"] - median_v) >= 25.0:
            anomalies.append(
                {
                    "id": item["id"],
                    "title": item["title"],
                    "category": item["category"],
                    "amount": round(item["amount"], 2),
                    "avg_category": round(median_v, 2),
                    "ratio": round(ratio, 1),
                    "date": item["date"],
                    "suggestion": (
                        tr(
                            "{ratio}x above the typical amount for {category} (median {median}). "
                            "If it is a one-off expense or a typo, it will not distort the rest of the analysis.",
                            ratio=number(ratio),
                            category=item["category"],
                            median=money(median_v),
                        )
                    ),
                }
            )
    anomalies.sort(key=lambda x: x["amount"], reverse=True)

    return {
        "period_label": period_label,
        "record_count": len(records),
        "total_income": round(total_income, 2),
        "total_expense": round(total_expense, 2),
        "total_net": round(total_income - total_expense, 2),
        "fixed_expense_total": round(fixed_expense_total, 2),
        "variable_expense_total": round(variable_expense_total, 2),
        "unclassified_expense_total": round(unclassified_expense_total, 2),
        "fixed_income_total": round(fixed_income_total, 2),
        "variable_income_total": round(variable_income_total, 2),
        "ref_month": ref_ym,
        "ref_income": round(ref_inc, 2),
        "ref_expense": round(ref_exp, 2),
        "ref_savings_rate": round(ref_rate, 1),
        "avg_monthly_income": round(avg_monthly_income, 2),
        "avg_monthly_expense": round(avg_monthly_expense, 2),
        "avg_monthly_surplus": round(avg_monthly_surplus, 2),
        "overall_savings_rate": round(overall_savings_rate, 1),
        "avg_ticket": round(avg_ticket, 2),
        "daily_burn": round(daily_burn, 2),
        "runway_days": runway_days,
        "micro_count": micro_count,
        "micro_total": round(micro_total, 2),
        "micro_share": round(micro_share, 1),
        "weekend_share": round(weekend_share, 1),
        "max_expense": max_expense,
        "monthly_series": monthly_series,
        "top_categories": top_categories,
        "weekday_pattern": weekday_pattern,
        "recurring_detected": recurring_detected[:10],
        "insights": insights,
        "optimization_tips": optimization_tips,
        "anomalies": anomalies[:8],
    }


def _expand_schedules_in_window(
    schedules: list[ScheduledItem],
    start_ms: int,
    end_ms: int,
    excluded_wallet_ids: set[int] | None = None,
) -> dict[datetime.date, float]:
    """Expande agendamentos (exceto transferências internas) por dia no intervalo."""
    daily_delta: dict[datetime.date, float] = defaultdict(float)
    excl = excluded_wallet_ids or set()
    for item in schedules:
        if not item.active or item.transfer_wallet_id is not None or item.wallet_id in excl:
            continue
        cur = item.next_datetime_ms
        guard = 0
        while cur is not None and cur <= end_ms and guard < 500:
            guard += 1
            if cur >= start_ms:
                d = _dt_from_ms(cur).date()
                daily_delta[d] += item.value
            cur = advance_schedule_ms(cur, item.frequency)
    return daily_delta


def forecast_cashflow(
    ledger: OinkoinLedger,
    days: int = 90,
    now_ms: int | None = None,
) -> dict[str, Any]:
    """Projeta saldo futuro usando EWMA recente + sazonalidade semanal + agendamentos."""
    days = max(7, min(730, int(days)))
    base_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    start_dt = _dt_from_ms(base_ms).date()
    end_ms = base_ms + days * 86_400_000

    # Agrega últimos 90 dias por dia para EWMA e sazonalidade semanal
    hist_days = 90
    hist_start_ms = base_ms - hist_days * 86_400_000
    daily_inc: dict[datetime.date, float] = defaultdict(float)
    daily_exp: dict[datetime.date, float] = defaultdict(float)
    wd_exp = [0.0] * 7
    wd_days = [0] * 7

    excl_ids = ledger.excluded_wallet_ids()
    for r in ledger.records:
        if r.get("transfer_wallet_id") is not None:
            continue
        if int(r.get("wallet_id") or -1) in excl_ids:
            continue
        ts = int(r.get("datetime") or 0)
        if ts < hist_start_ms or ts > base_ms:
            continue
        d = _dt_from_ms(ts).date()
        val = float(r.get("value") or 0.0)
        if r.get("category_type") == 1 or val > 0:
            daily_inc[d] += abs(val)
        else:
            daily_exp[d] += abs(val)

    ewma_inc = 0.0
    ewma_exp = 0.0
    alpha = 0.05
    net_samples: list[float] = []
    for i in range(hist_days, -1, -1):
        d = start_dt - datetime.timedelta(days=i)
        inc_v = daily_inc.get(d, 0.0)
        exp_v = daily_exp.get(d, 0.0)
        ewma_inc = alpha * inc_v + (1.0 - alpha) * ewma_inc
        ewma_exp = alpha * exp_v + (1.0 - alpha) * ewma_exp
        wd = d.weekday()
        wd_exp[wd] += exp_v
        wd_days[wd] += 1
        net_samples.append(inc_v - exp_v)

    # Fallback para média histórica global se os últimos 90 dias estiverem vazios
    if ewma_inc == 0.0 and ewma_exp == 0.0:
        beh = analyze_behavior(ledger, now_ms=base_ms)
        ewma_inc = beh["avg_monthly_income"] / 30.0
        ewma_exp = beh["avg_monthly_expense"] / 30.0

    # Multiplicadores de sazonalidade por dia da semana (normalizados para média 1.0)
    wd_avgs = [(wd_exp[i] / wd_days[i]) if wd_days[i] else 0.0 for i in range(7)]
    mean_wd = sum(wd_avgs) / 7.0
    wd_factors = [
        max(0.4, min(1.8, (a / mean_wd))) if mean_wd > 0 else 1.0
        for a in wd_avgs
    ]

    # Volatilidade diária para banda de confiança P10 / P90
    mean_net = sum(net_samples) / len(net_samples) if net_samples else 0.0
    var_net = sum((x - mean_net) ** 2 for x in net_samples) / max(1, len(net_samples))
    std_net = math.sqrt(var_net)

    current_balance = ledger.total_balance()
    sched_by_day = _expand_schedules_in_window(ledger.schedules, base_ms, end_ms, excluded_wallet_ids=excl_ids)

    bal_cons = current_balance
    bal_base = current_balance
    bal_opt = current_balance

    step = 1 if days <= 45 else (7 if days <= 180 else 15)
    points: list[dict[str, Any]] = [
        {
            "day": 0,
            "label": start_dt.strftime(day_month_format()),
            "conservative": round(bal_cons, 2),
            "base": round(bal_base, 2),
            "optimistic": round(bal_opt, 2),
        }
    ]

    scheduled_total = 0.0
    for d_idx in range(1, days + 1):
        cur_date = start_dt + datetime.timedelta(days=d_idx)
        sched_val = sched_by_day.get(cur_date, 0.0)
        scheduled_total += sched_val

        exp_today = ewma_exp * wd_factors[cur_date.weekday()]
        base_delta = (ewma_inc - exp_today) + sched_val
        bal_base += base_delta

        # Banda P10/P90 combina erro acumulado + desvio de cenário
        spread = max(abs(ewma_inc - exp_today) * 0.18 * d_idx, std_net * math.sqrt(d_idx) * 0.35)
        bal_cons = bal_base - spread
        bal_opt = bal_base + spread

        if d_idx % step == 0 or d_idx == days:
            points.append(
                {
                    "day": d_idx,
                    "label": cur_date.strftime(day_month_format()),
                    "conservative": round(bal_cons, 2),
                    "base": round(bal_base, 2),
                    "optimistic": round(bal_opt, 2),
                }
            )

    return {
        "days": days,
        "current_balance": round(current_balance, 2),
        "projected_conservative": round(bal_cons, 2),
        "projected_base": round(bal_base, 2),
        "projected_optimistic": round(bal_opt, 2),
        "scheduled_impact": round(scheduled_total, 2),
        "daily_avg_net": round(ewma_inc - ewma_exp, 2),
        "points": points,
    }


def simulate_investment(
    initial_amount: float,
    monthly_contribution: float,
    annual_rate_pct: float,
    years: int,
    annual_inflation_pct: float = 4.5,
) -> dict[str, Any]:
    """Simula crescimento patrimonial com juros compostos, aportes mensais e poder de compra."""
    initial = max(0.0, float(initial_amount))
    monthly = max(0.0, float(monthly_contribution))
    years = max(1, min(50, int(years)))
    r_annual = max(0.0, float(annual_rate_pct)) / 100.0
    inf_annual = max(0.0, float(annual_inflation_pct)) / 100.0

    r_monthly = (1.0 + r_annual) ** (1.0 / 12.0) - 1.0
    inf_monthly = (1.0 + inf_annual) ** (1.0 / 12.0) - 1.0

    gross = initial
    invested = initial
    points: list[dict[str, Any]] = [
        {
            "year": 0,
            "invested": round(invested, 2),
            "gross": round(gross, 2),
            "real": round(gross, 2),
            "interest": 0.0,
        }
    ]

    for m in range(1, years * 12 + 1):
        gross = gross * (1.0 + r_monthly) + monthly
        invested += monthly
        if m % 12 == 0:
            yr = m // 12
            deflator = (1.0 + inf_monthly) ** m
            real_val = gross / deflator if deflator > 0 else gross
            points.append(
                {
                    "year": yr,
                    "invested": round(invested, 2),
                    "gross": round(gross, 2),
                    "real": round(real_val, 2),
                    "interest": round(gross - invested, 2),
                }
            )

    last = points[-1]
    real_monthly_rate = ((1.0 + r_monthly) / (1.0 + inf_monthly) - 1.0) if (1.0 + inf_monthly) > 0 else r_monthly
    return {
        "years": years,
        "final_gross": last["gross"],
        "final_real": last["real"],
        "total_invested": last["invested"],
        "total_interest": last["interest"],
        "passive_gross_monthly": round(last["gross"] * r_monthly, 2),
        "passive_real_monthly": round(last["real"] * max(0.0, real_monthly_rate), 2),
        "points": points,
    }


def build_calendar_month(ledger: OinkoinLedger, year: int, month: int) -> dict[str, Any]:
    """Constrói grade mensal de calendário com receitas, despesas e agendamentos por dia."""
    first_wd, num_days = calendar.monthrange(year, month)  # first_wd: 0=Mon..6=Sun
    month_start = datetime.datetime(year, month, 1, 0, 0, 0)
    month_end = datetime.datetime(year, month, num_days, 23, 59, 59)
    s_ms = int(month_start.timestamp() * 1000)
    e_ms = int(month_end.timestamp() * 1000)

    wmap = ledger.wallet_map()
    day_items: dict[int, list[dict[str, Any]]] = defaultdict(list)
    day_inc: dict[int, float] = defaultdict(float)
    day_exp: dict[int, float] = defaultdict(float)
    day_sched: dict[int, int] = defaultdict(int)

    excl_ids = ledger.excluded_wallet_ids()
    for r in ledger.records:
        if int(r.get("wallet_id") or -1) in excl_ids:
            continue
        ts = int(r.get("datetime") or 0)
        if s_ms <= ts <= e_ms:
            dt = _dt_from_ms(ts)
            d = dt.day
            is_tr = r.get("transfer_wallet_id") is not None
            val = float(r.get("value") or 0.0)
            ctype = r.get("category_type")
            kind = "transfer" if is_tr else ("income" if (ctype == 1 or val > 0) else "expense")
            if kind == "income":
                day_inc[d] += abs(val)
            elif kind == "expense":
                day_exp[d] += abs(val)
            wid = int(r.get("wallet_id") or 0)
            day_items[d].append(
                {
                    "title": str(r.get("title") or r.get("category_name") or _kind_label(kind)),
                    "kind": kind,
                    "amount": round(abs(val), 2),
                    "wallet": str(wmap.get(wid, {}).get("name") or ""),
                    "time": dt.strftime("%H:%M"),
                    "scheduled": False,
                    "fixed": ledger.get_record_classification(r) == "fixed",
                }
            )

    for s in ledger.schedules:
        if not s.active or s.wallet_id in excl_ids:
            continue
        cur = s.next_datetime_ms
        guard = 0
        while cur is not None and cur <= e_ms and guard < 120:
            guard += 1
            if cur >= s_ms:
                dt = _dt_from_ms(cur)
                d = dt.day
                day_sched[d] += 1
                kind = "transfer" if s.transfer_wallet_id is not None else ("income" if s.value > 0 else "expense")
                day_items[d].append(
                    {
                        "title": f"⏰ {s.title}",
                        "kind": kind,
                        "amount": round(abs(s.value), 2),
                        "wallet": str(wmap.get(s.wallet_id, {}).get("name") or ""),
                        "time": tr("Scheduled"),
                        "scheduled": True,
                        "fixed": True,
                    }
                )
            cur = advance_schedule_ms(cur, s.frequency)

    cells: list[dict[str, Any]] = []
    for _ in range(first_wd):
        cells.append({"day": 0, "income": 0.0, "expense": 0.0, "expense_intensity": 0.0, "sched_count": 0, "items": []})

    max_day_expense = max(day_exp.values(), default=0.0)
    total_month_income = sum(day_inc.values())
    total_month_expense = sum(day_exp.values())

    today = datetime.date.today()
    for d in range(1, num_days + 1):
        exp_val = day_exp[d]
        intensity = round(exp_val / max_day_expense, 3) if max_day_expense > 0 and exp_val > 0 else 0.0
        cells.append(
            {
                "day": d,
                "is_today": (year == today.year and month == today.month and d == today.day),
                "income": round(day_inc[d], 2),
                "expense": round(exp_val, 2),
                "expense_intensity": intensity,
                "net": round(day_inc[d] - exp_val, 2),
                "tx_count": len(day_items[d]),
                "sched_count": day_sched[d],
                "items": day_items[d],
            }
        )

    while len(cells) % 7 != 0:
        cells.append({"day": 0, "income": 0.0, "expense": 0.0, "expense_intensity": 0.0, "sched_count": 0, "items": []})

    return {
        "year": year,
        "month": month,
        "label": month_year(year, month),
        "max_day_expense": round(max_day_expense, 2),
        "total_income": round(total_month_income, 2),
        "total_expense": round(total_month_expense, 2),
        "cells": cells,
    }


def compute_budgets_status(ledger: OinkoinLedger, now_ms: int | None = None) -> list[dict[str, Any]]:
    """Calcula gasto do mês atual vs. teto definido para cada categoria orçada."""
    budgets = ledger.budgets
    if not budgets:
        return []

    cur_recs, _ = filter_records_by_period(
        ledger.records,
        days=-2,
        now_ms=now_ms,
        excluded_wallet_ids=ledger.excluded_wallet_ids(),
    )
    spent_by_cat: dict[str, float] = defaultdict(float)
    for r in cur_recs:
        if r.get("transfer_wallet_id") is not None:
            continue
        val = float(r.get("value") or 0.0)
        if r.get("category_type") == 0 or val < 0:
            cat = str(r.get("category_name") or tr("Uncategorized")).lower()
            spent_by_cat[cat] += abs(val)

    cat_colors = {
        str(c.get("name") or "").lower(): argb_str_to_hex(c.get("color"))
        for c in ledger.categories
    }
    out: list[dict[str, Any]] = []
    for b in budgets:
        cname = str(b.get("category_name") or "")
        limit_v = float(b.get("limit") or 0.0)
        if not cname or limit_v <= 0:
            continue
        spent = spent_by_cat.get(cname.lower(), 0.0)
        pct = (spent / limit_v) * 100.0
        status = "over" if pct >= 100.0 else ("warning" if pct >= 80.0 else "ok")
        out.append(
            {
                "category": cname,
                "limit": round(limit_v, 2),
                "spent": round(spent, 2),
                "remaining": round(limit_v - spent, 2),
                "pct": round(pct, 1),
                "bar_pct": round(min(100.0, pct), 1),
                "status": status,
                "color": cat_colors.get(cname.lower(), "#3daee9"),
            }
        )
    out.sort(key=lambda x: x["pct"], reverse=True)
    return out
