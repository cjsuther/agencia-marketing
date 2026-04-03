"""Tool para que los agentes envíen contenido a la cola de aprobación."""
from __future__ import annotations

from rusvel.db.repositories import ContentRepository
from rusvel.models.content import ContentPost, ContentStatus


def submit_for_review(post_id: int) -> bool:
    """Submit a draft post for human review.

    Changes status from DRAFT to PENDING_APPROVAL.
    """
    repo = ContentRepository()
    try:
        return repo.update_status(post_id, ContentStatus.PENDING_APPROVAL)
    finally:
        repo.close()


def submit_posts_for_review(post_ids: list[int]) -> dict[int, bool]:
    """Submit multiple posts for review at once."""
    repo = ContentRepository()
    results = {}
    try:
        for pid in post_ids:
            results[pid] = repo.update_status(pid, ContentStatus.PENDING_APPROVAL)
    finally:
        repo.close()
    return results


def get_pending_posts() -> list[ContentPost]:
    """Get all posts pending approval."""
    repo = ContentRepository()
    try:
        return repo.get_by_status(ContentStatus.PENDING_APPROVAL)
    finally:
        repo.close()


def get_approved_posts() -> list[ContentPost]:
    """Get all approved posts ready for scheduling."""
    repo = ContentRepository()
    try:
        return repo.get_by_status(ContentStatus.APPROVED)
    finally:
        repo.close()
