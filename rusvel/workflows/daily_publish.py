"""Daily publish workflow.

Checks the calendar for approved content whose scheduled time has arrived,
publishes it to the corresponding platform, and updates statuses.
"""
from __future__ import annotations

from datetime import datetime

from rusvel.db.database import init_db
from rusvel.db.repositories import ContentRepository
from rusvel.models.calendar import CalendarStatus
from rusvel.models.content import ContentStatus
from rusvel.tools.calendar_tools import CalendarRepository


def run_daily_publish() -> list[dict]:
    """Check calendar and publish any content that's due.

    Returns:
        List of results with publish status for each entry
    """
    init_db()
    cal_repo = CalendarRepository()
    content_repo = ContentRepository()
    results = []

    try:
        ready = cal_repo.get_ready_to_publish()

        if not ready:
            return []

        for entry in ready:
            post = content_repo.get_by_id(entry.content_post_id)
            if not post:
                cal_repo.update_status(
                    entry.id, CalendarStatus.FAILED, "Post not found in database"
                )
                results.append({
                    "entry_id": entry.id,
                    "post_id": entry.content_post_id,
                    "status": "failed",
                    "error": "Post not found",
                })
                continue

            # Only publish approved content
            if post.status != ContentStatus.APPROVED:
                results.append({
                    "entry_id": entry.id,
                    "post_id": post.id,
                    "status": "skipped",
                    "reason": f"Post status is '{post.status.value}', not 'approved'",
                })
                continue

            try:
                result = _publish_post(post, entry.platform)
                cal_repo.update_status(
                    entry.id,
                    CalendarStatus.PUBLISHED,
                    f"Published: {result}",
                )
                content_repo.update_status(post.id, ContentStatus.PUBLISHED)
                results.append({
                    "entry_id": entry.id,
                    "post_id": post.id,
                    "platform": entry.platform,
                    "status": "published",
                    "result": result,
                })
            except Exception as e:
                cal_repo.update_status(
                    entry.id, CalendarStatus.FAILED, str(e)
                )
                results.append({
                    "entry_id": entry.id,
                    "post_id": post.id,
                    "platform": entry.platform,
                    "status": "failed",
                    "error": str(e),
                })

    finally:
        cal_repo.close()
        content_repo.close()

    return results


def _publish_post(post, platform: str) -> dict:
    """Publish a post to the specified platform.

    Args:
        post: ContentPost instance
        platform: "instagram"

    Returns:
        Platform response dict
    """
    if platform == "instagram":
        return _publish_to_instagram(post)
    else:
        raise ValueError(f"Unknown platform: {platform}")


def _publish_to_instagram(post) -> dict:
    """Publish to Instagram based on post type."""
    from rusvel.tools.instagram import (
        publish_photo,
        publish_carousel,
        publish_reel,
        publish_story,
    )

    caption_with_hashtags = post.caption
    if post.hashtags.primary or post.hashtags.secondary:
        caption_with_hashtags += "\n\n" + post.hashtags.to_string()

    if not post.media_urls:
        raise ValueError(
            f"Post #{post.id} has no media_urls. "
            "Add image/video URLs before publishing."
        )

    post_type = post.post_type.value

    if post_type == "feed":
        return publish_photo(
            image_url=post.media_urls[0],
            caption=caption_with_hashtags,
        )
    elif post_type == "carousel":
        return publish_carousel(
            image_urls=post.media_urls,
            caption=caption_with_hashtags,
        )
    elif post_type == "reel":
        return publish_reel(
            video_url=post.media_urls[0],
            caption=caption_with_hashtags,
        )
    elif post_type == "story":
        url = post.media_urls[0]
        if url.lower().endswith((".mp4", ".mov")):
            return publish_story(video_url=url)
        else:
            return publish_story(image_url=url)
    else:
        raise ValueError(f"Unknown post type: {post_type}")


