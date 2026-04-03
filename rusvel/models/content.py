from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class Platform(str, Enum):
    INSTAGRAM = "instagram"


class PostType(str, Enum):
    FEED = "feed"
    REEL = "reel"
    STORY = "story"
    CAROUSEL = "carousel"


class ContentStatus(str, Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"


class HashtagSet(BaseModel):
    primary: list[str] = Field(default_factory=list, description="5-10 hashtags de marca/nicho")
    secondary: list[str] = Field(default_factory=list, description="10-15 hashtags de alcance")

    def to_string(self) -> str:
        return " ".join(f"#{tag.lstrip('#')}" for tag in self.primary + self.secondary)


class ReelScript(BaseModel):
    hook: str = Field(description="Gancho inicial (primeros 3 segundos)")
    body: list[str] = Field(description="Segmentos del cuerpo del video")
    cta: str = Field(description="Call to action final")
    duration_seconds: int = Field(default=30, description="Duración objetivo en segundos")
    audio_suggestion: str | None = Field(default=None, description="Sugerencia de audio/música")


class ContentPost(BaseModel):
    id: int | None = None
    platform: Platform
    post_type: PostType
    caption: str
    title: str | None = None
    design_caption: str | None = None
    cta: str | None = None
    hashtags: HashtagSet = Field(default_factory=HashtagSet)
    media_urls: list[str] = Field(default_factory=list)
    reel_script: ReelScript | None = None
    status: ContentStatus = ContentStatus.DRAFT
    reviewer_notes: str | None = None
    canva_edit_url: str | None = None
    canva_view_url: str | None = None
    canva_design_id: str | None = None
    scheduled_for: datetime | None = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
