"""Instagram Graph API integration for Rusvel.

Handles publishing (photo, carousel, reel, story) and fetching insights.
Requires a Facebook App with Instagram Business Account connected.

API docs: https://developers.facebook.com/docs/instagram-platform/
"""
from __future__ import annotations

import time
from pathlib import Path

import httpx

from rusvel.config import INSTAGRAM_BUSINESS_ACCOUNT_ID
from rusvel.tools.meta_auth import get_access_token

IG_API_BASE = "https://graph.facebook.com/v21.0"


def _get_token() -> str:
    return get_access_token()


def _check_config() -> None:
    _get_token()  # Will raise if no valid token
    if not INSTAGRAM_BUSINESS_ACCOUNT_ID:
        raise RuntimeError("INSTAGRAM_BUSINESS_ACCOUNT_ID not configured in .env")


# --- Publishing ---

def publish_photo(
    image_url: str,
    caption: str,
) -> dict:
    """Publish a single photo post to Instagram.

    Args:
        image_url: Public URL of the image
        caption: Post caption with hashtags

    Returns:
        Dict with creation_id and post_id
    """
    _check_config()
    ig_id = INSTAGRAM_BUSINESS_ACCOUNT_ID

    # Step 1: Create media container
    resp = httpx.post(
        f"{IG_API_BASE}/{ig_id}/media",
        params={
            "image_url": image_url,
            "caption": caption,
            "access_token": _get_token(),
        },
        timeout=30,
    )
    resp.raise_for_status()
    creation_id = resp.json()["id"]

    # Step 2: Wait for container to be ready
    _wait_for_container(creation_id)

    # Step 3: Publish
    resp = httpx.post(
        f"{IG_API_BASE}/{ig_id}/media_publish",
        params={
            "creation_id": creation_id,
            "access_token": _get_token(),
        },
        timeout=30,
    )
    resp.raise_for_status()
    post_id = resp.json()["id"]

    return {"creation_id": creation_id, "post_id": post_id}


def publish_carousel(
    image_urls: list[str],
    caption: str,
) -> dict:
    """Publish a carousel post (multiple images) to Instagram.

    Args:
        image_urls: List of public image URLs (2-10 images)
        caption: Post caption

    Returns:
        Dict with post_id
    """
    _check_config()
    ig_id = INSTAGRAM_BUSINESS_ACCOUNT_ID

    if len(image_urls) < 2 or len(image_urls) > 10:
        raise ValueError("Carousel requires 2-10 images")

    # Step 1: Create individual media containers for each image
    children_ids = []
    for url in image_urls:
        resp = httpx.post(
            f"{IG_API_BASE}/{ig_id}/media",
            params={
                "image_url": url,
                "is_carousel_item": "true",
                "access_token": _get_token(),
            },
            timeout=30,
        )
        resp.raise_for_status()
        children_ids.append(resp.json()["id"])

    # Wait for all children
    for child_id in children_ids:
        _wait_for_container(child_id)

    # Step 2: Create carousel container
    resp = httpx.post(
        f"{IG_API_BASE}/{ig_id}/media",
        params={
            "media_type": "CAROUSEL",
            "children": ",".join(children_ids),
            "caption": caption,
            "access_token": _get_token(),
        },
        timeout=30,
    )
    resp.raise_for_status()
    creation_id = resp.json()["id"]

    _wait_for_container(creation_id)

    # Step 3: Publish
    resp = httpx.post(
        f"{IG_API_BASE}/{ig_id}/media_publish",
        params={
            "creation_id": creation_id,
            "access_token": _get_token(),
        },
        timeout=30,
    )
    resp.raise_for_status()
    return {"post_id": resp.json()["id"]}


def publish_reel(
    video_url: str,
    caption: str,
    cover_url: str | None = None,
    share_to_feed: bool = True,
) -> dict:
    """Publish a reel to Instagram.

    Args:
        video_url: Public URL of the video (MP4, 3-90 seconds, max 1GB)
        caption: Reel caption
        cover_url: Optional cover image URL
        share_to_feed: Whether to also show in feed

    Returns:
        Dict with post_id
    """
    _check_config()
    ig_id = INSTAGRAM_BUSINESS_ACCOUNT_ID

    params = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": str(share_to_feed).lower(),
        "access_token": _get_token(),
    }
    if cover_url:
        params["cover_url"] = cover_url

    # Step 1: Create container
    resp = httpx.post(
        f"{IG_API_BASE}/{ig_id}/media",
        params=params,
        timeout=60,
    )
    resp.raise_for_status()
    creation_id = resp.json()["id"]

    # Step 2: Wait (videos take longer)
    _wait_for_container(creation_id, max_attempts=30, interval=10)

    # Step 3: Publish
    resp = httpx.post(
        f"{IG_API_BASE}/{ig_id}/media_publish",
        params={
            "creation_id": creation_id,
            "access_token": _get_token(),
        },
        timeout=30,
    )
    resp.raise_for_status()
    return {"post_id": resp.json()["id"]}


def publish_story(
    image_url: str | None = None,
    video_url: str | None = None,
) -> dict:
    """Publish a story to Instagram.

    Provide either image_url or video_url, not both.
    """
    _check_config()
    ig_id = INSTAGRAM_BUSINESS_ACCOUNT_ID

    params = {
        "media_type": "STORIES",
        "access_token": _get_token(),
    }
    if image_url:
        params["image_url"] = image_url
    elif video_url:
        params["video_url"] = video_url
    else:
        raise ValueError("Provide either image_url or video_url")

    resp = httpx.post(
        f"{IG_API_BASE}/{ig_id}/media",
        params=params,
        timeout=60,
    )
    resp.raise_for_status()
    creation_id = resp.json()["id"]

    _wait_for_container(creation_id, max_attempts=20, interval=5)

    resp = httpx.post(
        f"{IG_API_BASE}/{ig_id}/media_publish",
        params={
            "creation_id": creation_id,
            "access_token": _get_token(),
        },
        timeout=30,
    )
    resp.raise_for_status()
    return {"post_id": resp.json()["id"]}


def _wait_for_container(
    container_id: str,
    max_attempts: int = 15,
    interval: int = 5,
) -> None:
    """Poll until a media container is ready for publishing."""
    for _ in range(max_attempts):
        resp = httpx.get(
            f"{IG_API_BASE}/{container_id}",
            params={
                "fields": "status_code,status",
                "access_token": _get_token(),
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        status = data.get("status_code", "")

        if status == "FINISHED":
            return
        if status == "ERROR":
            raise RuntimeError(f"Container error: {data.get('status', 'unknown')}")

        time.sleep(interval)

    raise TimeoutError(f"Container {container_id} not ready after {max_attempts * interval}s")


# --- Insights ---

def get_post_insights(post_id: str) -> dict:
    """Get insights for a specific post.

    Returns metrics: impressions, reach, engagement, saves, etc.
    """
    _check_config()
    metrics = "impressions,reach,likes,comments,shares,saved"

    resp = httpx.get(
        f"{IG_API_BASE}/{post_id}/insights",
        params={
            "metric": metrics,
            "access_token": _get_token(),
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json().get("data", [])

    result = {}
    for metric in data:
        result[metric["name"]] = metric["values"][0]["value"] if metric.get("values") else 0
    return result


def get_account_insights(period: str = "day") -> dict:
    """Get account-level insights.

    Args:
        period: "day", "week", or "days_28"
    """
    _check_config()
    ig_id = INSTAGRAM_BUSINESS_ACCOUNT_ID
    metrics = "impressions,reach,follower_count,profile_views"

    resp = httpx.get(
        f"{IG_API_BASE}/{ig_id}/insights",
        params={
            "metric": metrics,
            "period": period,
            "access_token": _get_token(),
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json().get("data", [])

    result = {}
    for metric in data:
        values = metric.get("values", [])
        result[metric["name"]] = values[-1]["value"] if values else 0
    return result


def get_account_info() -> dict:
    """Get basic account information (followers, media count, etc)."""
    _check_config()
    ig_id = INSTAGRAM_BUSINESS_ACCOUNT_ID

    resp = httpx.get(
        f"{IG_API_BASE}/{ig_id}",
        params={
            "fields": "id,name,username,followers_count,follows_count,media_count,biography",
            "access_token": _get_token(),
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def get_recent_media(limit: int = 10) -> list[dict]:
    """Get recent media posts from the account."""
    _check_config()
    ig_id = INSTAGRAM_BUSINESS_ACCOUNT_ID

    resp = httpx.get(
        f"{IG_API_BASE}/{ig_id}/media",
        params={
            "fields": "id,caption,media_type,timestamp,like_count,comments_count,permalink",
            "limit": limit,
            "access_token": _get_token(),
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json().get("data", [])
