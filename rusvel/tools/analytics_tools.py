"""Analytics tools for tracking and storing metrics from Instagram."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from rusvel.db.database import MetricSnapshotDB, AccountMetricsDB, get_session, init_db


class AnalyticsRepository:
    def __init__(self, session: Session | None = None):
        self.session = session or get_session()

    # --- Post Metrics ---

    def save_post_metrics(
        self,
        post_id: int,
        metrics_date: date,
        reach: int = 0,
        impressions: int = 0,
        likes: int = 0,
        comments: int = 0,
        shares: int = 0,
        saves: int = 0,
        engagement_rate: float = 0.0,
    ) -> MetricSnapshotDB:
        snapshot = MetricSnapshotDB(
            post_id=post_id,
            date=datetime.combine(metrics_date, datetime.min.time()),
            reach=reach,
            impressions=impressions,
            likes=likes,
            comments=comments,
            shares=shares,
            saves=saves,
            engagement_rate=engagement_rate,
        )
        self.session.add(snapshot)
        self.session.commit()
        return snapshot

    def get_post_metrics(self, post_id: int) -> list[MetricSnapshotDB]:
        return (
            self.session.query(MetricSnapshotDB)
            .filter(MetricSnapshotDB.post_id == post_id)
            .order_by(MetricSnapshotDB.date.desc())
            .all()
        )

    def get_metrics_by_date_range(
        self, start: date, end: date
    ) -> list[MetricSnapshotDB]:
        return (
            self.session.query(MetricSnapshotDB)
            .filter(
                MetricSnapshotDB.date >= datetime.combine(start, datetime.min.time()),
                MetricSnapshotDB.date <= datetime.combine(end, datetime.max.time()),
            )
            .order_by(MetricSnapshotDB.date)
            .all()
        )

    def get_top_posts(self, days: int = 30, limit: int = 5, metric: str = "likes") -> list[MetricSnapshotDB]:
        """Get top performing posts by a specific metric."""
        start = date.today() - timedelta(days=days)
        col = getattr(MetricSnapshotDB, metric, MetricSnapshotDB.likes)
        return (
            self.session.query(MetricSnapshotDB)
            .filter(MetricSnapshotDB.date >= datetime.combine(start, datetime.min.time()))
            .order_by(col.desc())
            .limit(limit)
            .all()
        )

    # --- Account Metrics ---

    def save_account_metrics(
        self,
        platform: str,
        metrics_date: date,
        followers: int = 0,
        follower_growth: int = 0,
        engagement_rate_avg: float = 0.0,
        top_post_ids: list[int] | None = None,
    ) -> AccountMetricsDB:
        entry = AccountMetricsDB(
            platform=platform,
            date=datetime.combine(metrics_date, datetime.min.time()),
            followers=followers,
            follower_growth=follower_growth,
            engagement_rate_avg=engagement_rate_avg,
            top_post_ids_json=top_post_ids or [],
        )
        self.session.add(entry)
        self.session.commit()
        return entry

    def get_account_metrics(
        self, platform: str, days: int = 30
    ) -> list[AccountMetricsDB]:
        start = date.today() - timedelta(days=days)
        return (
            self.session.query(AccountMetricsDB)
            .filter(
                AccountMetricsDB.platform == platform,
                AccountMetricsDB.date >= datetime.combine(start, datetime.min.time()),
            )
            .order_by(AccountMetricsDB.date)
            .all()
        )

    def get_latest_account_metrics(self, platform: str) -> AccountMetricsDB | None:
        return (
            self.session.query(AccountMetricsDB)
            .filter(AccountMetricsDB.platform == platform)
            .order_by(AccountMetricsDB.date.desc())
            .first()
        )

    # --- Aggregations ---

    def get_period_summary(self, days: int = 30) -> dict:
        """Get aggregated metrics for the last N days."""
        start = date.today() - timedelta(days=days)
        snapshots = self.get_metrics_by_date_range(start, date.today())

        if not snapshots:
            return {
                "period_days": days,
                "total_posts_tracked": 0,
                "total_reach": 0,
                "total_impressions": 0,
                "total_likes": 0,
                "total_comments": 0,
                "total_shares": 0,
                "total_saves": 0,
                "avg_engagement_rate": 0.0,
            }

        unique_posts = set(s.post_id for s in snapshots)
        total_reach = sum(s.reach for s in snapshots)
        total_impressions = sum(s.impressions for s in snapshots)
        total_likes = sum(s.likes for s in snapshots)
        total_comments = sum(s.comments for s in snapshots)
        total_shares = sum(s.shares for s in snapshots)
        total_saves = sum(s.saves for s in snapshots)
        avg_engagement = sum(s.engagement_rate for s in snapshots) / len(snapshots) if snapshots else 0

        return {
            "period_days": days,
            "total_posts_tracked": len(unique_posts),
            "total_reach": total_reach,
            "total_impressions": total_impressions,
            "total_likes": total_likes,
            "total_comments": total_comments,
            "total_shares": total_shares,
            "total_saves": total_saves,
            "avg_engagement_rate": round(avg_engagement, 4),
        }

    def close(self) -> None:
        self.session.close()


def fetch_and_store_ig_metrics() -> dict:
    """Fetch current metrics from Instagram and store them.

    Pulls insights for recent posts and account-level data.
    """
    from rusvel.tools.instagram import get_recent_media, get_post_insights, get_account_info

    init_db()
    repo = AnalyticsRepository()
    today = date.today()
    results = {"posts_updated": 0, "errors": []}

    try:
        # Account metrics
        try:
            account = get_account_info()
            latest = repo.get_latest_account_metrics("instagram")
            prev_followers = latest.followers if latest else 0
            current_followers = account.get("followers_count", 0)

            repo.save_account_metrics(
                platform="instagram",
                metrics_date=today,
                followers=current_followers,
                follower_growth=current_followers - prev_followers,
            )
        except Exception as e:
            results["errors"].append(f"Account metrics: {e}")

        # Post metrics
        try:
            recent = get_recent_media(limit=20)
            for post in recent:
                post_ig_id = post.get("id", "")
                try:
                    insights = get_post_insights(post_ig_id)
                    repo.save_post_metrics(
                        post_id=hash(post_ig_id) % 100000,  # Map IG ID to a numeric ID
                        metrics_date=today,
                        reach=insights.get("reach", 0),
                        impressions=insights.get("impressions", 0),
                        likes=insights.get("likes", post.get("like_count", 0)),
                        comments=insights.get("comments", post.get("comments_count", 0)),
                        shares=insights.get("shares", 0),
                        saves=insights.get("saved", 0),
                    )
                    results["posts_updated"] += 1
                except Exception as e:
                    results["errors"].append(f"Post {post_ig_id}: {e}")
        except Exception as e:
            results["errors"].append(f"Recent media: {e}")

    finally:
        repo.close()

    return results
