"""Campaign Manager Agent — manages paid campaigns, budget and A/B testing."""
from __future__ import annotations

import json

import anthropic

from rusvel.config import ANTHROPIC_API_KEY, CLAUDE_MODEL, load_prompt
from rusvel.db.database import init_db
from rusvel.db.repositories import ContentRepository
from rusvel.models.content import ContentStatus
from rusvel.tools.analytics_tools import AnalyticsRepository
from rusvel.tools.budget_tools import BudgetRepository


def _build_system_prompt() -> str:
    brand_guide = load_prompt("brand_guide.md")
    cm_prompt = load_prompt("campaign_manager.md")
    return f"{cm_prompt}\n\n---\n\n## Guía de Marca\n\n{brand_guide}"


def get_ad_recommendations(monthly_budget: float | None = None) -> str:
    """Get recommendations on which posts to boost and how to spend the budget.

    Args:
        monthly_budget: Monthly ad budget in ARS

    Returns:
        Recommendations text with JSON
    """
    init_db()
    content_repo = ContentRepository()
    analytics_repo = AnalyticsRepository()
    budget_repo = BudgetRepository()

    try:
        published = content_repo.get_by_status(ContentStatus.PUBLISHED)
        approved = content_repo.get_by_status(ContentStatus.APPROVED)
        all_posts = published + approved

        budget_summary = budget_repo.get_budget_summary()
        metrics_summary = analytics_repo.get_period_summary(30)
        top_posts = analytics_repo.get_top_posts(days=30, limit=5)

        context = {
            "monthly_budget": monthly_budget or "no definido",
            "budget_status": budget_summary,
            "metrics_last_30d": metrics_summary,
            "top_posts_by_likes": [
                {"post_id": tp.post_id, "likes": tp.likes, "saves": tp.saves, "reach": tp.reach}
                for tp in top_posts
            ],
            "available_posts": [
                {
                    "id": p.id,
                    "platform": p.platform.value,
                    "type": p.post_type.value,
                    "caption_preview": p.caption[:80],
                    "status": p.status.value,
                }
                for p in all_posts[:15]
            ],
        }

        prompt = (
            f"Analizá el estado actual de las campañas de Rusvel y dá recomendaciones:\n\n"
            f"{json.dumps(context, indent=2, ensure_ascii=False)}\n\n"
            f"Incluí:\n"
            f"1. Qué posts impulsar con pauta y por qué\n"
            f"2. Distribución de presupuesto recomendada\n"
            f"3. Propuesta de A/B tests\n"
            f"4. Audiencias objetivo\n"
            f"5. Formato JSON con las recomendaciones\n"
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
        content_repo.close()
        analytics_repo.close()
        budget_repo.close()


def evaluate_campaign_performance(campaign_id: int) -> str:
    """Evaluate a campaign's performance and suggest optimizations.

    Args:
        campaign_id: Campaign DB ID

    Returns:
        Performance evaluation text
    """
    init_db()
    budget_repo = BudgetRepository()
    analytics_repo = AnalyticsRepository()

    try:
        campaign = budget_repo.get_campaign(campaign_id)
        if not campaign:
            return f"Campaña #{campaign_id} no encontrada."

        spend_log = budget_repo.get_spend_log(campaign_id=campaign_id, days=90)
        metrics = analytics_repo.get_period_summary(30)

        context = {
            "campaign": {
                "name": campaign.name,
                "objective": campaign.objective,
                "status": campaign.status,
                "budget_total": campaign.budget_total,
                "budget_spent": campaign.budget_spent,
                "remaining": campaign.budget_total - campaign.budget_spent,
                "pct_used": round(campaign.budget_spent / campaign.budget_total * 100, 1) if campaign.budget_total > 0 else 0,
            },
            "spend_log": [
                {"amount": s.amount, "description": s.description, "date": str(s.date)}
                for s in spend_log[:20]
            ],
            "overall_metrics": metrics,
        }

        prompt = (
            f"Evaluá el rendimiento de esta campaña de Rusvel:\n\n"
            f"{json.dumps(context, indent=2, ensure_ascii=False)}\n\n"
            f"Incluí:\n"
            f"1. Evaluación general del rendimiento\n"
            f"2. ROI estimado\n"
            f"3. Qué funcionó y qué no\n"
            f"4. Recomendaciones para optimizar\n"
            f"5. Sugerencia: continuar, pausar o finalizar\n"
        )

        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        message = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=2000,
            system=_build_system_prompt(),
            messages=[{"role": "user", "content": prompt}],
        )

        return message.content[0].text

    finally:
        budget_repo.close()
        analytics_repo.close()
