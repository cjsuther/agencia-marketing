from __future__ import annotations

from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, Field


class CampaignStatus(str, Enum):
    PLANNING = "planning"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"


class CampaignObjective(str, Enum):
    AWARENESS = "awareness"
    ENGAGEMENT = "engagement"
    TRAFFIC = "traffic"
    CONVERSIONS = "conversions"


class Campaign(BaseModel):
    id: int | None = None
    name: str
    objective: CampaignObjective
    start_date: date
    end_date: date
    budget_total: float
    budget_spent: float = 0.0
    status: CampaignStatus = CampaignStatus.PLANNING
    description: str = ""
    created_at: datetime = Field(default_factory=datetime.now)


class AdRecommendation(BaseModel):
    campaign_id: int | None = None
    target_audience: str
    suggested_spend_daily: float
    suggested_duration_days: int
    creative_brief: str
    platform: str
    rationale: str
