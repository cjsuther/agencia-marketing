"""Budget tracking tools for campaign spend management."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from rusvel.db.database import BudgetLogDB, CampaignDB, get_session, init_db


class BudgetRepository:
    def __init__(self, session: Session | None = None):
        self.session = session or get_session()

    # --- Campaigns ---

    def create_campaign(
        self,
        name: str,
        objective: str,
        start_date: date,
        end_date: date,
        budget_total: float,
        description: str = "",
    ) -> CampaignDB:
        campaign = CampaignDB(
            name=name,
            objective=objective,
            start_date=datetime.combine(start_date, datetime.min.time()),
            end_date=datetime.combine(end_date, datetime.min.time()),
            budget_total=budget_total,
            budget_spent=0.0,
            status="planning",
            description=description,
        )
        self.session.add(campaign)
        self.session.commit()
        return campaign

    def get_campaign(self, campaign_id: int) -> CampaignDB | None:
        return self.session.get(CampaignDB, campaign_id)

    def get_active_campaigns(self) -> list[CampaignDB]:
        return (
            self.session.query(CampaignDB)
            .filter(CampaignDB.status.in_(["active", "planning"]))
            .order_by(CampaignDB.start_date)
            .all()
        )

    def get_all_campaigns(self) -> list[CampaignDB]:
        return (
            self.session.query(CampaignDB)
            .order_by(CampaignDB.created_at.desc())
            .all()
        )

    def update_campaign_status(self, campaign_id: int, status: str) -> bool:
        campaign = self.session.get(CampaignDB, campaign_id)
        if not campaign:
            return False
        campaign.status = status
        self.session.commit()
        return True

    # --- Budget Log ---

    def log_spend(
        self,
        amount: float,
        description: str,
        campaign_id: int | None = None,
    ) -> BudgetLogDB:
        entry = BudgetLogDB(
            campaign_id=campaign_id,
            amount=amount,
            description=description,
            date=datetime.now(),
        )
        self.session.add(entry)

        # Update campaign spent if linked
        if campaign_id:
            campaign = self.session.get(CampaignDB, campaign_id)
            if campaign:
                campaign.budget_spent += amount

        self.session.commit()
        return entry

    def get_spend_log(self, campaign_id: int | None = None, days: int = 30) -> list[BudgetLogDB]:
        start = datetime.now() - timedelta(days=days)
        query = self.session.query(BudgetLogDB).filter(BudgetLogDB.date >= start)
        if campaign_id:
            query = query.filter(BudgetLogDB.campaign_id == campaign_id)
        return query.order_by(BudgetLogDB.date.desc()).all()

    def get_total_spend(self, days: int = 30, campaign_id: int | None = None) -> float:
        logs = self.get_spend_log(campaign_id=campaign_id, days=days)
        return sum(log.amount for log in logs)

    def get_budget_summary(self) -> dict:
        """Get a summary of all budgets and spend."""
        campaigns = self.get_all_campaigns()
        total_budget = sum(c.budget_total for c in campaigns)
        total_spent = sum(c.budget_spent for c in campaigns)
        spend_30d = self.get_total_spend(days=30)
        spend_7d = self.get_total_spend(days=7)

        return {
            "total_campaigns": len(campaigns),
            "active_campaigns": len([c for c in campaigns if c.status in ("active", "planning")]),
            "total_budget_allocated": total_budget,
            "total_spent": total_spent,
            "remaining": total_budget - total_spent,
            "spend_last_30_days": spend_30d,
            "spend_last_7_days": spend_7d,
            "campaigns": [
                {
                    "id": c.id,
                    "name": c.name,
                    "status": c.status,
                    "budget": c.budget_total,
                    "spent": c.budget_spent,
                    "remaining": c.budget_total - c.budget_spent,
                    "pct_used": round(c.budget_spent / c.budget_total * 100, 1) if c.budget_total > 0 else 0,
                }
                for c in campaigns
            ],
        }

    def close(self) -> None:
        self.session.close()
