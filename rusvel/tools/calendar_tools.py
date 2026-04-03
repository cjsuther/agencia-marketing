"""Tools para gestionar el calendario de contenido."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from rusvel.db.database import CalendarEntryDB, get_session
from rusvel.models.calendar import CalendarEntry, CalendarStatus


class CalendarRepository:
    def __init__(self, session: Session | None = None):
        self.session = session or get_session()

    def add_entry(self, entry: CalendarEntry) -> CalendarEntry:
        """Add a new calendar entry."""
        db_entry = CalendarEntryDB(
            content_post_id=entry.content_post_id,
            platform=entry.platform,
            scheduled_datetime=entry.scheduled_datetime,
            status=entry.status.value,
            publish_result=entry.publish_result,
            created_at=entry.created_at,
        )
        self.session.add(db_entry)
        self.session.commit()
        entry.id = db_entry.id
        return entry

    def get_by_id(self, entry_id: int) -> CalendarEntry | None:
        db_entry = self.session.get(CalendarEntryDB, entry_id)
        if not db_entry:
            return None
        return self._to_model(db_entry)

    def get_by_date_range(self, start: datetime, end: datetime) -> list[CalendarEntry]:
        """Get calendar entries within a date range."""
        db_entries = (
            self.session.query(CalendarEntryDB)
            .filter(
                CalendarEntryDB.scheduled_datetime >= start,
                CalendarEntryDB.scheduled_datetime <= end,
            )
            .order_by(CalendarEntryDB.scheduled_datetime)
            .all()
        )
        return [self._to_model(e) for e in db_entries]

    def get_upcoming(self, limit: int = 20) -> list[CalendarEntry]:
        """Get upcoming scheduled entries."""
        now = datetime.now()
        db_entries = (
            self.session.query(CalendarEntryDB)
            .filter(
                CalendarEntryDB.scheduled_datetime >= now,
                CalendarEntryDB.status == CalendarStatus.SCHEDULED.value,
            )
            .order_by(CalendarEntryDB.scheduled_datetime)
            .limit(limit)
            .all()
        )
        return [self._to_model(e) for e in db_entries]

    def get_ready_to_publish(self) -> list[CalendarEntry]:
        """Get entries that are scheduled and their time has arrived."""
        now = datetime.now()
        db_entries = (
            self.session.query(CalendarEntryDB)
            .filter(
                CalendarEntryDB.scheduled_datetime <= now,
                CalendarEntryDB.status == CalendarStatus.SCHEDULED.value,
            )
            .order_by(CalendarEntryDB.scheduled_datetime)
            .all()
        )
        return [self._to_model(e) for e in db_entries]

    def update_status(self, entry_id: int, status: CalendarStatus, result: str | None = None) -> bool:
        db_entry = self.session.get(CalendarEntryDB, entry_id)
        if not db_entry:
            return False
        db_entry.status = status.value
        if result is not None:
            db_entry.publish_result = result
        self.session.commit()
        return True

    def delete_entry(self, entry_id: int) -> bool:
        db_entry = self.session.get(CalendarEntryDB, entry_id)
        if not db_entry:
            return False
        self.session.delete(db_entry)
        self.session.commit()
        return True

    def _to_model(self, db_entry: CalendarEntryDB) -> CalendarEntry:
        return CalendarEntry(
            id=db_entry.id,
            content_post_id=db_entry.content_post_id,
            platform=db_entry.platform,
            scheduled_datetime=db_entry.scheduled_datetime,
            status=db_entry.status,
            publish_result=db_entry.publish_result,
            created_at=db_entry.created_at,
        )

    def close(self) -> None:
        self.session.close()


def schedule_post(content_post_id: int, platform: str, scheduled_datetime: datetime) -> CalendarEntry:
    """Schedule a post for publishing at a specific time."""
    repo = CalendarRepository()
    try:
        entry = CalendarEntry(
            content_post_id=content_post_id,
            platform=platform,
            scheduled_datetime=scheduled_datetime,
        )
        return repo.add_entry(entry)
    finally:
        repo.close()
