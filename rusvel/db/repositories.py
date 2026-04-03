from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from rusvel.db.database import ContentPostDB, CalendarEntryDB, get_session
from rusvel.models.content import ContentPost, ContentStatus, HashtagSet, ReelScript


class ContentRepository:
    def __init__(self, session: Session | None = None):
        self.session = session or get_session()

    def save(self, post: ContentPost) -> ContentPost:
        """Save a content post to the database."""
        db_post = ContentPostDB(
            platform=post.platform.value,
            post_type=post.post_type.value,
            caption=post.caption,
            title=post.title,
            design_caption=post.design_caption,
            cta=post.cta,
            hashtags_json=post.hashtags.model_dump(),
            media_urls_json=post.media_urls,
            reel_script_json=post.reel_script.model_dump() if post.reel_script else None,
            status=post.status.value,
            reviewer_notes=post.reviewer_notes,
            canva_edit_url=post.canva_edit_url,
            canva_view_url=post.canva_view_url,
            canva_design_id=post.canva_design_id,
            scheduled_for=post.scheduled_for,
            created_at=post.created_at,
            updated_at=datetime.now(),
        )
        self.session.add(db_post)
        self.session.commit()
        post.id = db_post.id
        return post

    def get_by_id(self, post_id: int) -> ContentPost | None:
        """Get a content post by ID."""
        db_post = self.session.get(ContentPostDB, post_id)
        if not db_post:
            return None
        return self._to_model(db_post)

    def get_by_status(self, status: ContentStatus) -> list[ContentPost]:
        """Get all posts with a given status."""
        db_posts = (
            self.session.query(ContentPostDB)
            .filter(ContentPostDB.status == status.value)
            .order_by(ContentPostDB.created_at.desc())
            .all()
        )
        return [self._to_model(p) for p in db_posts]

    def update_status(self, post_id: int, status: ContentStatus, notes: str | None = None) -> bool:
        """Update a post's status."""
        db_post = self.session.get(ContentPostDB, post_id)
        if not db_post:
            return False
        db_post.status = status.value
        db_post.updated_at = datetime.now()
        if notes is not None:
            db_post.reviewer_notes = notes
        self.session.commit()
        return True

    def get_all(self) -> list[ContentPost]:
        """Get all content posts."""
        db_posts = (
            self.session.query(ContentPostDB)
            .order_by(ContentPostDB.created_at.desc())
            .all()
        )
        return [self._to_model(p) for p in db_posts]

    def _to_model(self, db_post: ContentPostDB) -> ContentPost:
        return ContentPost(
            id=db_post.id,
            platform=db_post.platform,
            post_type=db_post.post_type,
            caption=db_post.caption,
            title=db_post.title,
            design_caption=db_post.design_caption,
            cta=db_post.cta,
            hashtags=HashtagSet(**db_post.hashtags_json) if db_post.hashtags_json else HashtagSet(),
            media_urls=db_post.media_urls_json or [],
            reel_script=ReelScript(**db_post.reel_script_json) if db_post.reel_script_json else None,
            status=db_post.status,
            reviewer_notes=db_post.reviewer_notes,
            canva_edit_url=db_post.canva_edit_url,
            canva_view_url=db_post.canva_view_url,
            canva_design_id=db_post.canva_design_id,
            scheduled_for=db_post.scheduled_for,
            created_at=db_post.created_at,
            updated_at=db_post.updated_at,
        )

    def close(self) -> None:
        self.session.close()
