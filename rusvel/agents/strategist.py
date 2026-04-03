"""Strategist Agent — plans campaigns and content strategy."""
from __future__ import annotations

import json
from datetime import date, timedelta

import anthropic

from rusvel.config import ANTHROPIC_API_KEY, CLAUDE_MODEL, load_prompt
from rusvel.db.database import init_db
from rusvel.db.repositories import ContentRepository
from rusvel.models.content import ContentStatus
from rusvel.tools.analytics_tools import AnalyticsRepository


def _build_system_prompt() -> str:
    brand_guide = load_prompt("brand_guide.md")
    strategist_prompt = load_prompt("strategist.md")
    return f"{strategist_prompt}\n\n---\n\n## Guía de Marca\n\n{brand_guide}"


def plan_weekly_strategy(
    theme: str | None = None,
    budget: float | None = None,
) -> str:
    """Plan the content strategy for the upcoming week.

    Args:
        theme: Optional focus theme for the week
        budget: Optional weekly ad budget in ARS

    Returns:
        Strategy plan text
    """
    init_db()
    analytics_repo = AnalyticsRepository()
    content_repo = ContentRepository()

    try:
        # Gather context
        summary_7d = analytics_repo.get_period_summary(7)
        summary_30d = analytics_repo.get_period_summary(30)
        ig_account = analytics_repo.get_latest_account_metrics("instagram")
        published = content_repo.get_by_status(ContentStatus.PUBLISHED)
        recent_published = published[:10] if published else []

        context = {
            "today": date.today().isoformat(),
            "day_of_week": date.today().strftime("%A"),
            "metrics_last_7_days": summary_7d,
            "metrics_last_30_days": summary_30d,
            "account": {
                "followers": ig_account.followers if ig_account else "sin datos",
                "growth": ig_account.follower_growth if ig_account else "sin datos",
            },
            "recent_posts": [
                {
                    "platform": p.platform.value,
                    "type": p.post_type.value,
                    "caption_preview": p.caption[:80],
                }
                for p in recent_published
            ],
        }

        prompt = (
            f"Planificá la estrategia de contenido de Rusvel para la próxima semana.\n\n"
            f"Contexto actual:\n{json.dumps(context, indent=2, ensure_ascii=False)}\n\n"
        )
        if theme:
            prompt += f"Tema/foco especial de la semana: {theme}\n\n"
        if budget:
            prompt += f"Presupuesto semanal para ads: ${budget:,.0f} ARS\n\n"

        prompt += (
            "Incluí:\n"
            "1. Foco estratégico de la semana\n"
            "2. Plan día por día (lunes a domingo)\n"
            "3. Cantidad y tipo de posts por día\n"
            "4. Recomendación de pauta si hay presupuesto\n"
            "5. KPIs objetivo para la semana\n"
        )

        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        message = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=3000,
            system=_build_system_prompt(),
            messages=[{"role": "user", "content": prompt}],
        )

        return message.content[0].text

    finally:
        analytics_repo.close()
        content_repo.close()


def plan_campaign(
    name: str,
    objective: str,
    duration_days: int = 14,
    budget: float | None = None,
) -> str:
    """Plan a specific marketing campaign.

    Args:
        name: Campaign name (e.g., "Lanzamiento Wraps")
        objective: Campaign objective
        duration_days: Campaign duration
        budget: Total budget in ARS

    Returns:
        Campaign plan text
    """
    init_db()
    analytics_repo = AnalyticsRepository()

    try:
        summary = analytics_repo.get_period_summary(30)

        prompt = (
            f"Diseñá una campaña de marketing para Rusvel:\n\n"
            f"Nombre: {name}\n"
            f"Objetivo: {objective}\n"
            f"Duración: {duration_days} días\n"
        )
        if budget:
            prompt += f"Presupuesto total: ${budget:,.0f} ARS\n"

        prompt += (
            f"\nMétricas actuales (últimos 30 días):\n"
            f"{json.dumps(summary, indent=2, ensure_ascii=False)}\n\n"
            f"Incluí:\n"
            f"1. Concepto creativo de la campaña\n"
            f"2. Cronograma semana por semana\n"
            f"3. Tipos de contenido a crear\n"
            f"4. Distribución de presupuesto (si hay)\n"
            f"5. KPIs y métricas de éxito\n"
            f"6. Devolvé también el plan en formato JSON\n"
        )

        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        message = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=4000,
            system=_build_system_prompt(),
            messages=[{"role": "user", "content": prompt}],
        )

        return message.content[0].text

    finally:
        analytics_repo.close()


def analyze_competition(competitors: list[str] | None = None) -> str:
    """Provide competitive analysis recommendations.

    Args:
        competitors: List of competitor Instagram handles to consider

    Returns:
        Analysis and recommendations text
    """
    default_competitors = [
        "pancherías gourmet en Buenos Aires",
        "locales gastronómicos en Saavedra",
        "bares con shows en vivo en CABA",
    ]
    comp_list = competitors or default_competitors

    prompt = (
        f"Hacé un análisis estratégico de Rusvel considerando estos competidores/segmentos:\n\n"
        f"{json.dumps(comp_list, ensure_ascii=False)}\n\n"
        f"Analizá:\n"
        f"1. Ventajas competitivas de Rusvel\n"
        f"2. Oportunidades no explotadas\n"
        f"3. Amenazas del mercado\n"
        f"4. Recomendaciones de diferenciación en contenido\n"
        f"5. Ideas de colaboraciones o partnerships\n"
        f"\nBasate en tu conocimiento del mercado gastronómico argentino "
        f"y las tendencias de redes sociales actuales."
    )

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    message = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=3000,
        system=_build_system_prompt(),
        messages=[{"role": "user", "content": prompt}],
    )

    return message.content[0].text
