"""Notificações nativas KDE Plasma de vencimentos e dicas diárias (manhã, tarde e noite)."""

from __future__ import annotations

import datetime
import shutil
import subprocess
from typing import Any

from . import APP_ID
from .i18n import money, number, tr
from .oinkoin_format import ScheduledItem


def _play_notification_sound(urgency: str = "normal") -> None:
    """Reproduz som de notificação KDE/FreeDesktop sem bloquear a UI."""
    sound_file = (
        "/usr/share/sounds/freedesktop/stereo/bell.oga"
        if urgency == "critical"
        else "/usr/share/sounds/freedesktop/stereo/dialog-information.oga"
    )
    pw = shutil.which("pw-play") or shutil.which("paplay")
    if pw:
        try:
            subprocess.Popen([pw, sound_file], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            pass
    canberra = shutil.which("canberra-gtk-play")
    if canberra:
        try:
            subprocess.Popen([canberra, "-i", "message-new-instant"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass


def send_desktop_notification(title: str, body: str, urgency: str = "normal", play_sound: bool = True) -> bool:
    """Envia notificação desktop via notify-send (KDE Plasma) com som."""
    exe = shutil.which("notify-send")
    if not exe:
        return False
    try:
        subprocess.Popen(
            [
                exe,
                "-a", "Koin",
                "-i", APP_ID,
                "-u", urgency,
                "-h", "string:sound-name:message-new-instant",
                title,
                body,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if play_sound:
            _play_notification_sound(urgency)
        return True
    except Exception:
        return False


def current_day_slot(dt: datetime.datetime | None = None) -> str | None:
    """Retorna 'morning' (08:00-11:59), 'afternoon' (13:00-17:59) ou 'night' (19:00-22:59)."""
    now = dt or datetime.datetime.now()
    h = now.hour
    if 8 <= h < 12:
        return "morning"
    if 13 <= h < 18:
        return "afternoon"
    if 19 <= h < 23:
        return "night"
    return None


def due_schedules_summary(schedules: list[ScheduledItem], now_dt: datetime.datetime | None = None) -> tuple[int, list[str]]:
    """Retorna (quantidade, linhas) para agendamentos vencidos ou vencendo hoje/amanhã."""
    now = now_dt or datetime.datetime.now()
    today = now.date()
    tomorrow = today + datetime.timedelta(days=1)
    lines: list[str] = []
    for s in schedules:
        if not s.active:
            continue
        due_date = datetime.datetime.fromtimestamp(s.next_datetime_ms / 1000.0).date()
        if due_date < today:
            lines.append(tr("Overdue: {title} ({amount})", title=s.title, amount=money(abs(s.value))))
        elif due_date == today:
            lines.append(tr("Due today: {title} ({amount})", title=s.title, amount=money(abs(s.value))))
        elif due_date == tomorrow:
            lines.append(tr("Due tomorrow: {title} ({amount})", title=s.title, amount=money(abs(s.value))))
    return len(lines), lines


def due_schedules_tomorrow(schedules: list[ScheduledItem], now_dt: datetime.datetime | None = None) -> list[str]:
    """Lines for active schedules due tomorrow."""
    now = now_dt or datetime.datetime.now()
    tomorrow = now.date() + datetime.timedelta(days=1)
    return [
        tr("Due tomorrow: {title} ({amount})", title=s.title, amount=money(abs(s.value)))
        for s in schedules
        if s.active and datetime.datetime.fromtimestamp(s.next_datetime_ms / 1000.0).date() == tomorrow
    ]


def _activity_stats(records: list[dict[str, Any]] | None, now_dt: datetime.datetime) -> tuple[int | None, int]:
    """Retorna (dias_desde_ultimo_registro, streak_de_dias_consecutivos)."""
    if not records:
        return None, 0
    dates: set[datetime.date] = set()
    latest_ts = 0
    for r in records:
        ts = int(r.get("datetime") or 0)
        if ts > latest_ts:
            latest_ts = ts
        if ts > 0:
            dates.add(datetime.datetime.fromtimestamp(ts / 1000.0).date())
    if latest_ts <= 0 or not dates:
        return None, 0

    today = now_dt.date()
    latest_date = datetime.datetime.fromtimestamp(latest_ts / 1000.0).date()
    days_since = max(0, (today - latest_date).days)

    streak = 0
    cursor = today if today in dates else (today - datetime.timedelta(days=1))
    while cursor in dates:
        streak += 1
        cursor -= datetime.timedelta(days=1)
    return days_since, streak


def build_daily_tip(
    behavior: dict[str, Any],
    slot: str,
    schedules: list[ScheduledItem],
    total_balance: float = 0.0,
    budgets: list[dict[str, Any]] | None = None,
    records: list[dict[str, Any]] | None = None,
    vaults: list[dict[str, Any]] | None = None,
    now_dt: datetime.datetime | None = None,
) -> tuple[str, str]:
    """Gera notificação inteligente e contextual para manhã, tarde ou noite."""
    now = now_dt or datetime.datetime.now()
    due_cnt, due_lines = due_schedules_summary(schedules, now_dt=now)
    tips = behavior.get("optimization_tips") or []
    anomalies = behavior.get("anomalies") or []
    alert_budgets = [b for b in (budgets or []) if b.get("status") in ("warning", "over")]
    weekday = now.weekday()  # 4=Sex, 5=Sáb, 6=Dom
    days_since, streak = _activity_stats(records, now)

    # Cofres próximos da meta
    near_goal_vaults = []
    for v in (vaults or []):
        bal = float(v.get("balance") or 0.0)
        goal = float(v.get("goal") or 0.0)
        if goal > 0 and 0.75 * goal <= bal < goal:
            near_goal_vaults.append((v.get("name", tr("Vault")), (bal / goal) * 100.0, goal - bal))

    if slot == "morning":
        title = tr("Koin • Good morning! Money radar")
        if due_cnt > 0:
            body = tr("{count} upcoming payment(s): {items}", count=due_cnt, items=" | ".join(due_lines[:2]))
        elif total_balance < 0:
            body = tr("Heads up: your overall balance is negative ({amount}). Review your spending today.", amount=money(total_balance))
        elif days_since is None:
            body = tr("Good morning! Record your first entry today to start tracking your spending.")
        elif days_since >= 3:
            body = tr("No new entries for {days} days! Write down your spending to stay on top of it.", days=days_since)
        elif alert_budgets:
            b0 = alert_budgets[0]
            body = tr("Budget '{category}' at {pct}% ({spent} / {limit}).", category=b0["category"], pct=number(b0["pct"], 0), spent=money(b0["spent"]), limit=money(b0["limit"]))
        elif anomalies:
            a0 = anomalies[0]
            body = tr("Recent anomaly: {title} ({amount}, {ratio}x the usual for {category}).", title=a0["title"], amount=money(a0["amount"]), ratio=number(a0["ratio"]), category=a0["category"])
        else:
            burn = float(behavior.get("daily_burn") or 0.0)
            runway = int(behavior.get("runway_days") or -1)
            if runway > 0:
                body = tr("Daily spending: {amount}/day. At this pace, your balance lasts ~{days} days.", amount=money(burn), days=runway)
            else:
                body = tr("Current balance: {balance} • Average spending: {amount}/day.", balance=money(total_balance), amount=money(burn))
        return title, body

    if slot == "afternoon":
        title = tr("Koin • Afternoon insight")
        candidates: list[str] = []
        if days_since is not None and days_since >= 2:
            candidates.append(
                tr("You have not recorded anything for {days} days. 30 seconds now keeps things from slipping!", days=days_since)
            )
        if streak >= 3:
            candidates.append(
                tr("{days}-day streak of tracking your finances! Consistency brings clarity.", days=streak)
            )
        wk_share = float(behavior.get("weekend_share") or 0.0)
        if weekday >= 4 and wk_share >= 32.0:
            candidates.append(
                tr("Weekends account for {pct}% of your spending. Set a limit before going out.", pct=number(wk_share, 0))
            )
        if near_goal_vaults:
            vname, pct, missing = near_goal_vaults[0]
            candidates.append(
                tr("Vault '{name}' has reached {pct}% of its goal! {amount} to go.", name=vname, pct=number(pct, 0), amount=money(missing))
            )
        if tips:
            candidates.append(f"{tips[0]['title']}: {tips[0]['detail']}")
        if behavior.get("micro_count", 0) >= 5:
            candidates.append(
                tr(
                    "Small purchases (≤ {limit}): {count} purchases add up to {total} ({pct}% of expenses).",
                    limit=money(30, 0),
                    count=behavior["micro_count"],
                    total=money(behavior["micro_total"]),
                    pct=number(behavior.get("micro_share", 0), 0),
                )
            )
        if float(behavior.get("unclassified_expense_total") or 0.0) > 0:
            candidates.append(
                tr("Mark your categories as Fixed or Variable in Transactions to unlock savings goals.")
            )
        if float(behavior.get("total_net") or 0.0) > 0 and (vaults or []):
            v0 = vaults[0].get("name", tr("Vault"))
            candidates.append(
                tr("Positive balance this period! How about setting some aside in the vault '{name}'?", name=v0)
            )

        if candidates:
            body = candidates[now.toordinal() % len(candidates)]
        else:
            body = tr("Savings rate in the period: {pct}%.", pct=number(behavior.get("overall_savings_rate", 0.0)))
        return title, body

    # night
    title = tr("Koin • End of the day")
    tomorrow_lines = due_schedules_tomorrow(schedules, now_dt=now)
    if tomorrow_lines:
        body = tr("Reminder for tomorrow: {item}.", item=tomorrow_lines[0])
    elif due_cnt > 0:
        body = tr("Before you call it a day: {item}.", item=due_lines[0])
    elif days_since is None or days_since >= 1:
        if days_since is None:
            body = tr("No entries recorded yet. How about writing down today's spending before the day ends?")
        elif days_since == 1:
            body = tr("No entries recorded today. How about writing down today's spending before the day ends?")
        else:
            body = tr(
                "No entries for {days} days. How about writing down today's spending before the day ends?",
                days=days_since,
            )
    else:
        net = float(behavior.get("total_net") or 0.0)
        rate = float(behavior.get("overall_savings_rate") or 0.0)
        sign = "+" if net >= 0 else ""
        body = tr("Day recorded! Result for the period: {amount} (savings rate {pct}%).", amount=sign + money(net), pct=number(rate))
        if streak >= 2:
            body += " " + tr("Streak: {days} days.", days=streak)
    return title, body
