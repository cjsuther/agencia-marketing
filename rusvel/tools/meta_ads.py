"""Meta Marketing API integration for Instagram ads.

Handles creating campaigns, ad sets, creatives, ads, and reading insights.
Supports boosting existing Instagram posts and creating new ad campaigns.

API docs: https://developers.facebook.com/docs/marketing-apis/
"""
from __future__ import annotations

import json

import httpx

from rusvel.config import (
    INSTAGRAM_BUSINESS_ACCOUNT_ID,
    META_AD_ACCOUNT_ID,
    META_PAGE_ID,
)
from rusvel.tools.meta_auth import get_access_token

ADS_API_BASE = "https://graph.facebook.com/v21.0"


def _check_ads_config() -> None:
    if not META_AD_ACCOUNT_ID:
        raise RuntimeError("META_AD_ACCOUNT_ID not configured in .env")
    if not META_PAGE_ID:
        raise RuntimeError("META_PAGE_ID not configured in .env")


# --- Campaigns ---

OBJECTIVES = {
    "awareness": "OUTCOME_AWARENESS",
    "traffic": "OUTCOME_TRAFFIC",
    "engagement": "OUTCOME_ENGAGEMENT",
    "leads": "OUTCOME_LEADS",
    "sales": "OUTCOME_SALES",
}


def create_campaign(
    name: str,
    objective: str = "engagement",
    status: str = "PAUSED",
) -> dict:
    """Create an ad campaign.

    Args:
        name: Campaign name
        objective: One of: awareness, traffic, engagement, leads, sales
        status: PAUSED or ACTIVE

    Returns:
        Dict with campaign id
    """
    _check_ads_config()
    obj = OBJECTIVES.get(objective, objective)

    resp = httpx.post(
        f"{ADS_API_BASE}/{META_AD_ACCOUNT_ID}/campaigns",
        data={
            "name": name,
            "objective": obj,
            "special_ad_categories": "[]",
            "is_adset_budget_sharing_enabled": "false",
            "status": status,
            "access_token": get_access_token(),
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def get_campaigns(status: str | None = None) -> list[dict]:
    """List campaigns from the ad account.

    Args:
        status: Filter by status (ACTIVE, PAUSED, etc.)
    """
    _check_ads_config()
    params = {
        "fields": "id,name,objective,status,daily_budget,lifetime_budget,created_time",
        "access_token": get_access_token(),
    }
    if status:
        params["filtering"] = json.dumps([{"field": "effective_status", "operator": "IN", "value": [status]}])

    resp = httpx.get(
        f"{ADS_API_BASE}/{META_AD_ACCOUNT_ID}/campaigns",
        params=params,
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json().get("data", [])


# --- Ad Sets ---

def create_adset(
    name: str,
    campaign_id: str,
    daily_budget: int,
    optimization_goal: str = "POST_ENGAGEMENT",
    placements: list[str] | None = None,
    age_min: int = 18,
    age_max: int = 55,
    countries: list[str] | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    status: str = "PAUSED",
) -> dict:
    """Create an ad set with Instagram targeting.

    Args:
        name: Ad set name
        campaign_id: Campaign ID from create_campaign()
        daily_budget: Daily budget in cents (e.g., 50000 = $500 ARS or $5 USD)
        optimization_goal: REACH, POST_ENGAGEMENT, LINK_CLICKS, IMPRESSIONS, etc.
        placements: Instagram placements. Default: feed, story, reels
        age_min: Minimum age
        age_max: Maximum age
        countries: Target countries. Default: ["AR"]
        start_time: ISO 8601 start time
        end_time: ISO 8601 end time
        status: PAUSED or ACTIVE

    Returns:
        Dict with adset id
    """
    _check_ads_config()

    if placements is None:
        placements = ["stream", "story", "reels"]
    if countries is None:
        countries = ["AR"]

    targeting = {
        "publisher_platforms": ["instagram"],
        "instagram_positions": placements,
        "geo_locations": {"countries": countries},
        "age_min": age_min,
        "age_max": age_max,
        "targeting_automation": {"advantage_audience": 0},
    }

    data = {
        "name": name,
        "campaign_id": campaign_id,
        "billing_event": "IMPRESSIONS",
        "optimization_goal": optimization_goal,
        "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
        "daily_budget": daily_budget,
        "targeting": json.dumps(targeting),
        "status": status,
        "access_token": get_access_token(),
    }

    if start_time:
        data["start_time"] = start_time
    if end_time:
        data["end_time"] = end_time

    resp = httpx.post(
        f"{ADS_API_BASE}/{META_AD_ACCOUNT_ID}/adsets",
        data=data,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# --- Creatives ---

def create_creative_from_post(name: str, ig_media_id: str) -> dict:
    """Create an ad creative from an existing Instagram post.

    Args:
        name: Creative name
        ig_media_id: Instagram media ID (from publishing or get_recent_media)

    Returns:
        Dict with creative id
    """
    _check_ads_config()

    resp = httpx.post(
        f"{ADS_API_BASE}/{META_AD_ACCOUNT_ID}/adcreatives",
        data={
            "name": name,
            "source_instagram_media_id": ig_media_id,
            "access_token": get_access_token(),
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def create_creative_from_image(
    name: str,
    image_url: str,
    message: str,
    link: str = "",
    cta_type: str = "LEARN_MORE",
) -> dict:
    """Create an ad creative with a new image.

    Args:
        name: Creative name
        image_url: Public URL of the image
        message: Ad text/caption
        link: Destination URL
        cta_type: LEARN_MORE, SHOP_NOW, SIGN_UP, BOOK_NOW, SEND_MESSAGE, etc.

    Returns:
        Dict with creative id
    """
    _check_ads_config()

    story_spec = {
        "page_id": META_PAGE_ID,
        "instagram_actor_id": INSTAGRAM_BUSINESS_ACCOUNT_ID,
        "link_data": {
            "image_url": image_url,
            "message": message,
        },
    }

    if link:
        story_spec["link_data"]["link"] = link
        story_spec["link_data"]["call_to_action"] = {
            "type": cta_type,
            "value": {"link": link},
        }

    resp = httpx.post(
        f"{ADS_API_BASE}/{META_AD_ACCOUNT_ID}/adcreatives",
        data={
            "name": name,
            "object_story_spec": json.dumps(story_spec),
            "access_token": get_access_token(),
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# --- Ads ---

def create_ad(
    name: str,
    adset_id: str,
    creative_id: str,
    status: str = "PAUSED",
) -> dict:
    """Create an ad linking a creative to an ad set.

    Args:
        name: Ad name
        adset_id: Ad set ID
        creative_id: Creative ID
        status: PAUSED or ACTIVE

    Returns:
        Dict with ad id
    """
    _check_ads_config()

    resp = httpx.post(
        f"{ADS_API_BASE}/{META_AD_ACCOUNT_ID}/ads",
        data={
            "name": name,
            "adset_id": adset_id,
            "creative": json.dumps({"creative_id": creative_id}),
            "status": status,
            "access_token": get_access_token(),
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# --- Boost (shortcut) ---

def boost_post(
    ig_media_id: str,
    daily_budget: int,
    days: int = 7,
    objective: str = "engagement",
    placements: list[str] | None = None,
    age_min: int = 18,
    age_max: int = 55,
    countries: list[str] | None = None,
) -> dict:
    """Boost an existing Instagram post as an ad (end-to-end).

    Creates campaign + ad set + creative + ad in one call.
    Everything is created in PAUSED state for review.

    Args:
        ig_media_id: Instagram media ID to boost
        daily_budget: Daily budget in cents
        days: Duration in days
        objective: awareness, traffic, engagement, leads, sales
        placements: Instagram placements (default: feed, story, reels)
        age_min: Minimum age
        age_max: Maximum age
        countries: Target countries (default: AR)

    Returns:
        Dict with all created IDs (campaign, adset, creative, ad)
    """
    from datetime import datetime, timedelta

    start = datetime.now().strftime("%Y-%m-%dT%H:%M:%S-0300")
    end = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S-0300")

    # Map objective to compatible optimization_goal
    obj_to_goal = {
        "awareness": ("OUTCOME_AWARENESS", "REACH"),
        "traffic": ("OUTCOME_TRAFFIC", "LINK_CLICKS"),
        "engagement": ("OUTCOME_AWARENESS", "REACH"),
        "leads": ("OUTCOME_LEADS", "LEAD_GENERATION"),
        "sales": ("OUTCOME_SALES", "OFFSITE_CONVERSIONS"),
    }
    mapped = obj_to_goal.get(objective, ("OUTCOME_AWARENESS", "REACH"))

    # 1. Campaign
    campaign = create_campaign(
        name=f"Boost - {ig_media_id[:20]}",
        objective=mapped[0],
        status="PAUSED",
    )
    campaign_id = campaign["id"]

    # 2. Ad Set
    adset = create_adset(
        name=f"AdSet - IG {objective}",
        campaign_id=campaign_id,
        daily_budget=daily_budget,
        optimization_goal=mapped[1],
        placements=placements,
        age_min=age_min,
        age_max=age_max,
        countries=countries,
        start_time=start,
        end_time=end,
        status="PAUSED",
    )
    adset_id = adset["id"]

    # 3. Creative from existing post
    creative = create_creative_from_post(
        name=f"Creative - {ig_media_id[:20]}",
        ig_media_id=ig_media_id,
    )
    creative_id = creative["id"]

    # 4. Ad
    ad = create_ad(
        name=f"Ad - Boost",
        adset_id=adset_id,
        creative_id=creative_id,
        status="PAUSED",
    )

    return {
        "campaign_id": campaign_id,
        "adset_id": adset_id,
        "creative_id": creative_id,
        "ad_id": ad["id"],
        "status": "PAUSED",
        "daily_budget": daily_budget,
        "duration_days": days,
    }


# --- Insights ---

def get_insights(
    object_id: str,
    fields: str = "impressions,reach,spend,cpm,cpc,ctr,clicks,actions",
    date_preset: str = "last_7d",
    breakdowns: str | None = None,
) -> list[dict]:
    """Get ad insights/metrics for any ad object.

    Args:
        object_id: Campaign, ad set, or ad ID
        fields: Comma-separated metric fields
        date_preset: last_7d, last_14d, last_30d, this_month, etc.
        breakdowns: Optional: age, gender, placement

    Returns:
        List of insight data dicts
    """
    params = {
        "fields": fields,
        "date_preset": date_preset,
        "access_token": get_access_token(),
    }
    if breakdowns:
        params["breakdowns"] = breakdowns

    resp = httpx.get(
        f"{ADS_API_BASE}/{object_id}/insights",
        params=params,
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json().get("data", [])


def get_account_ad_insights(
    date_preset: str = "last_30d",
) -> list[dict]:
    """Get account-level ad insights."""
    _check_ads_config()
    return get_insights(
        META_AD_ACCOUNT_ID,
        fields="impressions,reach,spend,cpm,cpc,ctr,clicks,frequency,actions",
        date_preset=date_preset,
    )


def get_campaign_insights(campaign_id: str, date_preset: str = "last_7d") -> list[dict]:
    """Get campaign-level insights."""
    return get_insights(
        campaign_id,
        fields="impressions,reach,spend,cpm,cpc,ctr,clicks,actions,cost_per_result",
        date_preset=date_preset,
    )


# --- Management ---

def update_status(object_id: str, status: str) -> dict:
    """Update the status of a campaign, ad set, or ad.

    Args:
        object_id: The object ID
        status: ACTIVE, PAUSED, or DELETED
    """
    resp = httpx.post(
        f"{ADS_API_BASE}/{object_id}",
        data={
            "status": status,
            "access_token": get_access_token(),
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()
