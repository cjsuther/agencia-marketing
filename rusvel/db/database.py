from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    Float,
    Integer,
    JSON,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from rusvel.config import DATABASE_URL


class Base(DeclarativeBase):
    pass


class ContentPostDB(Base):
    __tablename__ = "content_posts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    platform = Column(String(20), nullable=False)
    post_type = Column(String(20), nullable=False)
    caption = Column(Text, nullable=False)
    title = Column(String(500), nullable=True)
    design_caption = Column(String(1000), nullable=True)
    cta = Column(String(500), nullable=True)
    hashtags_json = Column(JSON, default=dict)
    media_urls_json = Column(JSON, default=list)
    reel_script_json = Column(JSON, nullable=True)
    status = Column(String(20), default="draft")
    reviewer_notes = Column(Text, nullable=True)
    canva_edit_url = Column(String(1000), nullable=True)
    canva_view_url = Column(String(1000), nullable=True)
    canva_design_id = Column(String(200), nullable=True)
    scheduled_for = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class CalendarEntryDB(Base):
    __tablename__ = "calendar_entries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    content_post_id = Column(Integer, nullable=False)
    platform = Column(String(20), nullable=False)
    scheduled_datetime = Column(DateTime, nullable=False)
    status = Column(String(20), default="scheduled")
    publish_result = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class CampaignDB(Base):
    __tablename__ = "campaigns"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    objective = Column(String(50), nullable=False)
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    budget_total = Column(Float, default=0.0)
    budget_spent = Column(Float, default=0.0)
    status = Column(String(20), default="planning")
    description = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)


class MetricSnapshotDB(Base):
    __tablename__ = "metric_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    post_id = Column(Integer, nullable=False)
    date = Column(DateTime, nullable=False)
    reach = Column(Integer, default=0)
    impressions = Column(Integer, default=0)
    likes = Column(Integer, default=0)
    comments = Column(Integer, default=0)
    shares = Column(Integer, default=0)
    saves = Column(Integer, default=0)
    engagement_rate = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.now)


class AccountMetricsDB(Base):
    __tablename__ = "account_metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    platform = Column(String(20), nullable=False)
    date = Column(DateTime, nullable=False)
    followers = Column(Integer, default=0)
    follower_growth = Column(Integer, default=0)
    engagement_rate_avg = Column(Float, default=0.0)
    top_post_ids_json = Column(JSON, default=list)
    created_at = Column(DateTime, default=datetime.now)


class BudgetLogDB(Base):
    __tablename__ = "budget_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(Integer, nullable=True)
    amount = Column(Float, nullable=False)
    description = Column(Text, default="")
    date = Column(DateTime, default=datetime.now)
    created_at = Column(DateTime, default=datetime.now)


class MediaAssetDB(Base):
    __tablename__ = "media_assets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String(500), nullable=False)
    local_path = Column(String(1000), nullable=True)
    canva_asset_id = Column(String(200), nullable=True)
    category = Column(String(50), nullable=False)  # panchos, local, panchup, bebidas, clientes, videos
    tags_json = Column(JSON, default=list)
    media_type = Column(String(20), default="image")  # image, video
    uploaded_to_canva = Column(Integer, default=0)  # 0=no, 1=yes
    public_url = Column(String(1000), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class BrandTemplateDB(Base):
    __tablename__ = "brand_templates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    design_type = Column(String(50), nullable=False)  # instagram_feed, instagram_story, etc.
    canva_design_id = Column(String(200), nullable=True)
    canva_edit_url = Column(String(2000), nullable=True)
    description = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)


engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)


def init_db() -> None:
    """Create all tables."""
    Base.metadata.create_all(engine)


def get_session() -> Session:
    """Get a new database session."""
    return SessionLocal()
