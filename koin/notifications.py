"""Notificações nativas KDE Plasma de vencimentos e dicas diárias (manhã, tarde e noite)."""

from __future__ import annotations

import datetime
import shutil
import subprocess
from typing import Any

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
                "-i", "koin",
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
            lines.append(f"Vencido: {s.title} (R$ {abs(s.value):.2f})")
        elif due_date == today:
            lines.append(f"Vence hoje: {s.title} (R$ {abs(s.value):.2f})")
        elif due_date == tomorrow:
            lines.append(f"Vence amanhã: {s.title} (R$ {abs(s.value):.2f})")
    return len(lines), lines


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
            near_goal_vaults.append((v.get("name", "Cofre"), (bal / goal) * 100.0, goal - bal))

    if slot == "morning":
        title = "Koin • Bom dia! Radar Financeiro"
        if due_cnt > 0:
            body = f"{due_cnt} compromisso(s): " + " | ".join(due_lines[:2])
        elif total_balance < 0:
            body = f"Atenção: saldo geral das contas está negativo (R$ {total_balance:.2f}). Revise seus gastos hoje."
        elif days_since is None:
            body = "Bom dia! Registre seu primeiro lançamento hoje para começar a acompanhar seus gastos."
        elif days_since >= 3:
            body = f"Faz {days_since} dias sem novos registros! Anote seus gastos para manter o controle em dia."
        elif alert_budgets:
            b0 = alert_budgets[0]
            body = f"Orçamento '{b0['category']}' em {b0['pct']:.0f}% (R$ {b0['spent']:.2f} / R$ {b0['limit']:.2f})."
        elif anomalies:
            a0 = anomalies[0]
            body = f"Anomalia recente: {a0['title']} (R$ {a0['amount']:.2f}, {a0['ratio']:.1f}x a média de {a0['category']})."
        else:
            burn = float(behavior.get("daily_burn") or 0.0)
            runway = int(behavior.get("runway_days") or -1)
            if runway > 0:
                body = f"Gasto diário: R$ {burn:.2f}/dia. No ritmo atual, saldo cobre ~{runway} dias."
            else:
                body = f"Saldo atual: R$ {total_balance:.2f} • Ritmo médio de saída: R$ {burn:.2f}/dia."
        return title, body

    if slot == "afternoon":
        title = "Koin • Insight da Tarde"
        candidates: list[str] = []
        if days_since is not None and days_since >= 2:
            candidates.append(
                f"Você está há {days_since} dias sem registrar movimentações. 30 segundos agora evitam esquecimentos!"
            )
        if streak >= 3:
            candidates.append(
                f"Sequência ativa de {streak} dias registrando suas finanças! Consistência gera clareza."
            )
        wk_share = float(behavior.get("weekend_share") or 0.0)
        if weekday >= 4 and wk_share >= 32.0:
            candidates.append(
                f"Fim de semana concentra {wk_share:.0f}% dos seus gastos. Defina um teto antes de sair."
            )
        if near_goal_vaults:
            vname, pct, missing = near_goal_vaults[0]
            candidates.append(
                f"Cofre '{vname}' já atingiu {pct:.0f}% da meta! Faltam R$ {missing:.2f} para concluir."
            )
        if tips:
            candidates.append(f"{tips[0]['title']}: {tips[0]['detail']}")
        if behavior.get("micro_count", 0) >= 5:
            candidates.append(
                f"Microgastos (≤ R$ 30): {behavior['micro_count']} compras somam "
                f"R$ {behavior['micro_total']:.2f} ({behavior.get('micro_share', 0):.0f}% das despesas)."
            )
        if float(behavior.get("unclassified_expense_total") or 0.0) > 0:
            candidates.append(
                "Classifique seus gastos como Fixo ou Variável em Lançamentos para destravar metas de economia."
            )
        if float(behavior.get("total_net") or 0.0) > 0 and (vaults or []):
            v0 = vaults[0].get("name", "Cofre")
            candidates.append(
                f"Saldo positivo no período! Que tal separar uma reserva no cofre '{v0}'?"
            )

        if candidates:
            body = candidates[now.toordinal() % len(candidates)]
        else:
            body = f"Taxa de poupança no período: {behavior.get('overall_savings_rate', 0.0):.1f}%."
        return title, body

    # night
    title = "Koin • Fechamento do Dia"
    tomorrow_lines = [ln for ln in due_lines if ln.startswith("Vence amanhã")]
    if tomorrow_lines:
        body = f"Lembrete para amanhã: {tomorrow_lines[0]}."
    elif due_cnt > 0:
        body = f"Atenção antes de fechar o dia: {due_lines[0]}."
    elif days_since is None or days_since >= 1:
        msg_dias = "Nenhum lançamento registrado ainda." if days_since is None else (
            "Nenhum lançamento registrado hoje." if days_since == 1 else f"Há {days_since} dias sem registros."
        )
        body = f"{msg_dias} Que tal anotar os gastos de hoje antes de encerrar o dia?"
    else:
        net = float(behavior.get("total_net") or 0.0)
        rate = float(behavior.get("overall_savings_rate") or 0.0)
        sign = "+" if net >= 0 else "-"
        streak_txt = f" • Sequência: {streak} dias" if streak >= 2 else ""
        body = f"Dia registrado! Resultado do período: {sign}R$ {abs(net):.2f} (poupança de {rate:.1f}%){streak_txt}."
    return title, body
