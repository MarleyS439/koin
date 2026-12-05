"""Integração com o servidor Ollama local para análise financeira inteligente."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from .i18n import tr

OLLAMA_BASE = "http://127.0.0.1:11434"
_VISION_HINTS = ("moondream", "llava", "bakllava", "minicpm-v")


def _model_priority(name: str) -> tuple[int, str]:
    low = name.lower()
    if any(v in low for v in _VISION_HINTS):
        return (2, low)
    if any(k in low for k in ("llama", "qwen", "gemma", "mistral", "phi", "bonsai")):
        return (0, low)
    return (1, low)


def list_ollama_models(timeout: float = 2.5) -> list[str]:
    """Lista modelos do Ollama priorizando modelos de texto/raciocínio."""
    req = urllib.request.Request(f"{OLLAMA_BASE}/api/tags", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        names = [str(m.get("name")) for m in data.get("models", []) if m.get("name")]
        return sorted(names, key=_model_priority)
    except Exception:
        return []


def analyze_with_ollama(
    model: str,
    balance: float,
    behavior: dict[str, Any],
    forecast: dict[str, Any],
    timeout: float = 180.0,
) -> str:
    """Envia métricas agregadas ao Ollama via streaming para evitar timeouts."""
    if any(v in model.lower() for v in _VISION_HINTS):
        raise RuntimeError(
            tr(
                "The model '{model}' is meant for vision/images and may hang on text. "
                "Choose a text model (e.g. llama3.2:latest or qwen2.5:3b-instruct).",
                model=model,
            )
        )

    anomalies_txt = "; ".join(
        f"{a['title'][:18]}({a['ratio']:.1f}x avg {a['category']})"
        for a in behavior.get("anomalies", [])[:2]
    )
    peak_day = max(behavior.get("weekday_pattern", [{"day": "-", "total": 0}]), key=lambda x: x["total"])["day"]
    var_exp = float(behavior.get("variable_expense_total", 0))
    unclass_exp = float(behavior.get("unclassified_expense_total", 0))

    # Prompt focado em padrões ocultos, sem Markdown, explicativo e objetivo
    # The data line uses fixed English keys; the instructions follow the interface language.
    data_line = (
        f"SavingsRate={behavior.get('overall_savings_rate', 0):.1f}%, "
        f"Fixed={behavior.get('fixed_expense_total', 0):.0f}, "
        f"ConfirmedVariable={var_exp:.0f}, "
        f"Unclassified={unclass_exp:.0f}, "
        f"Weekend={behavior.get('weekend_share', 0):.0f}%, WeeklyPeak={peak_day}, "
        f"SmallPurchases={behavior.get('micro_count', 0)}x, "
        f"Forecast{forecast.get('days', 90)}d={forecast.get('projected_base', 0):.0f} (current={balance:.0f}), "
        f"Anomalies=[{anomalies_txt or '-'}]"
    )
    prompt = tr(
        "You are a personal finance advisor. Answer in English.\n"
        "MANDATORY RULES:\n"
        "- Do NOT use Markdown formatting (no **, no ###, no *, no backticks).\n"
        "- Do NOT repeat the numbers or totals given below.\n"
        "- Explain why behind each recommendation while staying objective (max 160 words).\n"
        "- Do not assume unclassified expenses can be cut.\n\n"
        "Data: {data}.\n\n"
        "Structure the answer as 3 short numbered paragraphs (1., 2., 3.) in plain text:\n"
        "1. A behavioral pattern or hidden risk you identified and why it matters.\n"
        "2. A practical habit change or anomaly review (respecting fixed and unclassified expenses).\n"
        "3. A liquidity and savings strategy for next month.",
        data=data_line,
    )

    payload = json.dumps(
        {
            "model": model,
            "prompt": prompt,
            "stream": True,
            "options": {"num_ctx": 2048, "num_predict": 380, "temperature": 0.35},
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_BASE}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    chunks: list[str] = []
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8").strip()
                if not line:
                    continue
                obj = json.loads(line)
                if obj.get("response"):
                    chunks.append(str(obj["response"]))
                if obj.get("done"):
                    break
        text = "".join(chunks).strip()
        if not text:
            raise RuntimeError(tr("The model returned an empty answer."))
        # Remove qualquer resquício de formatação Markdown
        import re as _re
        text = _re.sub(r"\*\*(.*?)\*\*", r"\1", text)
        text = _re.sub(r"`(.*?)`", r"\1", text)
        text = _re.sub(r"^#{1,6}\s*", "", text, flags=_re.MULTILINE)
        return text
    except urllib.error.URLError as exc:
        raise RuntimeError(tr("Ollama is not available at {url}: {reason}", url=OLLAMA_BASE, reason=exc.reason)) from exc
    except Exception as exc:
        raise RuntimeError(tr("Ollama analysis failed: {error}", error=exc)) from exc
