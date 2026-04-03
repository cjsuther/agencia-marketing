from __future__ import annotations

import json
from datetime import datetime

import anthropic

from rusvel.config import ANTHROPIC_API_KEY, CLAUDE_MODEL, load_prompt
from rusvel.db.database import init_db
from rusvel.db.repositories import ContentRepository
from rusvel.models.content import ContentStatus
from rusvel.tools.calendar_tools import CalendarRepository, schedule_post


def _build_system_prompt() -> str:
    brand_guide = load_prompt("brand_guide.md")
    scheduler_prompt = load_prompt("scheduler.md")
    return f"{scheduler_prompt}\n\n---\n\n## Guía de Marca\n\n{brand_guide}"


def schedule_approved_content() -> list[dict]:
    """Schedule all approved content that hasn't been scheduled yet.

    Returns list of scheduling results.
    """
    init_db()
    content_repo = ContentRepository()
    cal_repo = CalendarRepository()

    try:
        approved = content_repo.get_by_status(ContentStatus.APPROVED)
        if not approved:
            return []

        # Get already scheduled post IDs to avoid duplicates
        upcoming = cal_repo.get_upcoming(limit=100)
        scheduled_ids = {e.content_post_id for e in upcoming}

        # Filter to only unscheduled posts
        to_schedule = [p for p in approved if p.id not in scheduled_ids]
        if not to_schedule:
            return []

        # Build prompt with posts to schedule
        posts_info = []
        for post in to_schedule:
            posts_info.append({
                "id": post.id,
                "platform": post.platform.value,
                "post_type": post.post_type.value,
                "caption_preview": post.caption[:100],
                "has_reel_script": post.reel_script is not None,
            })

        # Get existing schedule for context
        existing = []
        for entry in upcoming:
            post = content_repo.get_by_id(entry.content_post_id)
            existing.append({
                "post_id": entry.content_post_id,
                "platform": entry.platform,
                "datetime": entry.scheduled_datetime.isoformat(),
                "caption_preview": post.caption[:50] if post else "?",
            })

        prompt = (
            f"Hoy es {datetime.now().strftime('%A %d/%m/%Y')}.\n\n"
            f"Posts aprobados para programar:\n{json.dumps(posts_info, indent=2, ensure_ascii=False)}\n\n"
        )
        if existing:
            prompt += f"Posts ya programados (no mover):\n{json.dumps(existing, indent=2, ensure_ascii=False)}\n\n"
        prompt += (
            "Programá cada post en el mejor horario posible para los próximos días. "
            "Devolvé un array JSON con los horarios."
        )

        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        system_prompt = _build_system_prompt()

        message = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=2048,
            system=system_prompt,
            messages=[{"role": "user", "content": prompt}],
        )

        response_text = message.content[0].text
        schedule_entries = _parse_schedule(response_text)

        results = []
        for entry_data in schedule_entries:
            post_id = entry_data.get("content_post_id")
            platform = entry_data.get("platform", "instagram")
            dt_str = entry_data.get("scheduled_datetime", "")
            rationale = entry_data.get("rationale", "")

            if not post_id or not dt_str:
                continue

            try:
                scheduled_dt = datetime.fromisoformat(dt_str)
                cal_entry = schedule_post(post_id, platform, scheduled_dt)
                results.append({
                    "post_id": post_id,
                    "scheduled": scheduled_dt.isoformat(),
                    "platform": platform,
                    "rationale": rationale,
                    "calendar_entry_id": cal_entry.id,
                })
            except (ValueError, Exception) as e:
                results.append({
                    "post_id": post_id,
                    "error": str(e),
                })

        return results
    finally:
        content_repo.close()
        cal_repo.close()


def _parse_schedule(response_text: str) -> list[dict]:
    """Parse scheduling JSON from agent response."""
    text = response_text.strip()

    # Try to extract JSON array
    if "```json" in text:
        parts = text.split("```json")
        for part in parts[1:]:
            json_str = part.split("```")[0].strip()
            try:
                data = json.loads(json_str)
                if isinstance(data, list):
                    return data
                return [data]
            except json.JSONDecodeError:
                continue

    # Try raw JSON
    for start_char, end_char in [("[", "]"), ("{", "}")]:
        start = text.find(start_char)
        end = text.rfind(end_char)
        if start != -1 and end != -1 and end > start:
            try:
                data = json.loads(text[start : end + 1])
                if isinstance(data, list):
                    return data
                return [data]
            except json.JSONDecodeError:
                continue

    return []
