"""Integração com o servidor Ollama local para análise financeira inteligente."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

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
            f"O modelo '{model}' é voltado para visão/imagens e pode travar em texto. "
            "Escolha um modelo de texto (ex: llama3.2:latest ou qwen2.5:3b-instruct)."
        )

    anomalies_txt = "; ".join(
        f"{a['title'][:18]}({a['ratio']:.1f}x media {a['category']})"
        for a in behavior.get("anomalies", [])[:2]
    )
    peak_day = max(behavior.get("weekday_pattern", [{"day": "-", "total": 0}]), key=lambda x: x["total"])["day"]
    var_exp = float(behavior.get("variable_expense_total", 0))
    unclass_exp = float(behavior.get("unclassified_expense_total", 0))

    # Prompt focado em padrões ocultos, sem Markdown, explicativo e objetivo
    prompt = (
        "Você é um consultor financeiro pessoal. Responda em português do Brasil.\n"
        "REGRAS OBRIGATÓRIAS:\n"
        "- NÃO use formatação Markdown (sem **, sem ###, sem *, sem crases).\n"
        "- NÃO repita os números ou totais informados abaixo.\n"
        "- Seja explicativo no porquê de cada recomendação, mantendo objetividade (máx 160 palavras).\n\n"
        f"Dados: Poupança={behavior.get('overall_savings_rate', 0):.1f}%, "
        f"Fixos={behavior.get('fixed_expense_total', 0):.0f}, "
        f"VariaveisConfirmados={var_exp:.0f}, "
        f"NaoClassificados={unclass_exp:.0f} (não presuma que são cortáveis), "
        f"FimDeSemana={behavior.get('weekend_share', 0):.0f}%, PicoSemanal={peak_day}, "
        f"Microgastos={behavior.get('micro_count', 0)}x, "
        f"Prev{forecast.get('days', 90)}d={forecast.get('projected_base', 0):.0f} (atual={balance:.0f}), "
        f"Anomalias=[{anomalies_txt or 'nenhuma'}].\n\n"
        "Estruture em 3 parágrafos curtos numerados (1., 2., 3.) com texto limpo:\n"
        "1. Padrão comportamental ou risco oculto identificado e por que ele importa.\n"
        "2. Ajuste prático de hábito ou revisão de anomalia (respeitando fixos e não classificados).\n"
        "3. Estratégia de liquidez e reserva para o próximo mês."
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
            raise RuntimeError("O modelo retornou resposta vazia.")
        # Remove qualquer resquício de formatação Markdown
        import re as _re
        text = _re.sub(r"\*\*(.*?)\*\*", r"\1", text)
        text = _re.sub(r"`(.*?)`", r"\1", text)
        text = _re.sub(r"^#{1,6}\s*", "", text, flags=_re.MULTILINE)
        return text
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Ollama indisponível em {OLLAMA_BASE}: {exc.reason}") from exc
    except Exception as exc:
        raise RuntimeError(f"Erro na análise Ollama: {exc}") from exc
