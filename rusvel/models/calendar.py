from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class CalendarStatus(str, Enum):
    SCHEDULED = "scheduled"
    PUBLISHED = "published"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CalendarEntry(BaseModel):
    id: int | None = None
    content_post_id: int
    platform: str
    scheduled_datetime: datetime
    status: CalendarStatus = CalendarStatus.SCHEDULED
    publish_result: str | None = None
    created_at: datetime = Field(default_factory=datetime.now)
