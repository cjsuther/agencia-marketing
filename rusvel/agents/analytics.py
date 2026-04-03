"""Analytics Agent — generates reports and optimization recommendations."""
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
    analytics_prompt = load_prompt("analytics.md")
    return f"{analytics_prompt}\n\n---\n\n## Guía de Marca\n\n{brand_guide}"


def generate_report(
    period_days: int = 30,
    report_type: str = "mensual",
) -> str:
    """Generate an analytics report for the given period.

    Args:
        period_days: Number of days to analyze (7=semanal, 30=mensual)
        report_type: "semanal" or "mensual"

    Returns:
        The report text
    """
    init_db()
    analytics_repo = AnalyticsRepository()
    content_repo = ContentRepository()

    try:
        # Gather data
        summary = analytics_repo.get_period_summary(period_days)
        top_posts_data = analytics_repo.get_top_posts(days=period_days, limit=5)
        ig_account = analytics_repo.get_latest_account_metrics("instagram")

        # Get content info for top posts
        all_posts = content_repo.get_by_status(ContentStatus.PUBLISHED)
        published_count = len(all_posts)

        # Build context for the agent
        data_context = {
            "report_type": report_type,
            "period_days": period_days,
            "date_start": (date.today() - timedelta(days=period_days)).isoformat(),
            "date_end": date.today().isoformat(),
            "summary": summary,
            "total_published_posts": published_count,
            "account_metrics": {
                "followers": ig_account.followers if ig_account else 0,
                "follower_growth": ig_account.follower_growth if ig_account else 0,
            } if ig_account else None,
            "top_posts": [
                {
                    "post_id": tp.post_id,
                    "likes": tp.likes,
                    "comments": tp.comments,
                    "shares": tp.shares,
                    "saves": tp.saves,
                    "reach": tp.reach,
                    "engagement_rate": tp.engagement_rate,
                }
                for tp in top_posts_data
            ],
        }

        prompt = (
            f"Generá un reporte {report_type} de Rusvel con estos datos:\n\n"
            f"{json.dumps(data_context, indent=2, ensure_ascii=False)}\n\n"
            f"Si no hay datos suficientes, indicalo y dá recomendaciones generales "
            f"basadas en las mejores prácticas para un negocio gastronómico en Instagram."
        )

        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        system_prompt = _build_system_prompt()

        message = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=3000,
            system=system_prompt,
            messages=[{"role": "user", "content": prompt}],
        )

        return message.content[0].text

    finally:
        analytics_repo.close()
        content_repo.close()


def analyze_post(post_id: int) -> str:
    """Analyze a specific post's performance and give recommendations."""
    init_db()
    analytics_repo = AnalyticsRepository()
    content_repo = ContentRepository()

    try:
        post = content_repo.get_by_id(post_id)
        if not post:
            return f"Post #{post_id} no encontrado."

        metrics = analytics_repo.get_post_metrics(post_id)

        data_context = {
            "post_id": post_id,
            "platform": post.platform.value,
            "post_type": post.post_type.value,
            "caption": post.caption,
            "hashtags": post.hashtags.to_string(),
            "has_reel_script": post.reel_script is not None,
            "status": post.status.value,
            "metrics": [
                {
                    "date": m.date.isoformat() if hasattr(m.date, 'isoformat') else str(m.date),
                    "reach": m.reach,
                    "impressions": m.impressions,
                    "likes": m.likes,
                    "comments": m.comments,
                    "shares": m.shares,
                    "saves": m.saves,
                    "engagement_rate": m.engagement_rate,
                }
                for m in metrics
            ],
        }

        prompt = (
            f"Analizá el rendimiento de este post de Rusvel:\n\n"
            f"{json.dumps(data_context, indent=2, ensure_ascii=False)}\n\n"
            f"Dá un análisis breve y 3 recomendaciones concretas para mejorar."
        )

        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        system_prompt = _build_system_prompt()

        message = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=1500,
            system=system_prompt,
            messages=[{"role": "user", "content": prompt}],
        )

        return message.content[0].text

    finally:
        analytics_repo.close()
        content_repo.close()
