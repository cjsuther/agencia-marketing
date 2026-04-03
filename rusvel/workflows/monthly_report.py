"""Monthly report workflow.

Generates a comprehensive monthly analytics report combining
data from all platforms and agent analysis.
"""
from __future__ import annotations

from datetime import date, timedelta

from rusvel.agents.analytics import generate_report
from rusvel.db.database import init_db
from rusvel.tools.analytics_tools import AnalyticsRepository


def run_monthly_report() -> str:
    """Generate a full monthly report.

    Returns:
        The complete report text
    """
    return generate_report(period_days=30, report_type="mensual")


def run_weekly_report() -> str:
    """Generate a weekly report.

    Returns:
        The complete report text
    """
    return generate_report(period_days=7, report_type="semanal")
