from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class MetricSnapshot(BaseModel):
    id: int | None = None
    post_id: int
    date: date
    reach: int = 0
    impressions: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    engagement_rate: float = 0.0
    created_at: datetime = Field(default_factory=datetime.now)


class AccountMetrics(BaseModel):
    id: int | None = None
    platform: str
    date: date
    followers: int = 0
    follower_growth: int = 0
    engagement_rate_avg: float = 0.0
    top_post_ids: list[int] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.now)
