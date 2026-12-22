"""Read-only aggregated funnel metrics CLI (zero PII output, works on SQLite & PostgreSQL)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_ROOT_DIR = Path(__file__).resolve().parent.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

from dotenv import load_dotenv
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import AnalyticsEvent, EmailLog, FamilyProfile, Purchase, User, WaitlistSignup


def collect_report(days: int = 30) -> dict:
    load_dotenv()
    db_url = get_settings().normalized_database_url
    connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    engine = create_engine(db_url, connect_args=connect_args, future=True)
    since = datetime.now(timezone.utc) - timedelta(days=max(1, days))

    with Session(engine) as db:
        total_users = db.scalar(select(func.count()).select_from(User)) or 0
        founding_members = (
            db.scalar(
                select(func.count()).select_from(User).where(User.founding_member_active.is_(True))
            )
            or 0
        )
        family_profiles = db.scalar(select(func.count()).select_from(FamilyProfile)) or 0

        waitlist_rows = db.execute(
            select(WaitlistSignup.product_code, WaitlistSignup.billing_country, func.count())
            .group_by(WaitlistSignup.product_code, WaitlistSignup.billing_country)
        ).all()
        waitlist_summary = [
            {"product_code": prod, "country": country, "count": int(cnt)}
            for prod, country, cnt in waitlist_rows
        ]

        purchase_rows = db.execute(
            select(Purchase.product_code, Purchase.status, func.count())
            .group_by(Purchase.product_code, Purchase.status)
        ).all()
        purchase_summary = [
            {"product_code": prod, "status": status, "count": int(cnt)}
            for prod, status, cnt in purchase_rows
        ]

        briefs_sent = (
            db.scalar(
                select(func.count()).select_from(EmailLog).where(EmailLog.created_at >= since)
            )
            or 0
        )
        brief_clicks = (
            db.scalar(
                select(func.coalesce(func.sum(EmailLog.click_count), 0))
                .select_from(EmailLog)
                .where(EmailLog.created_at >= since)
            )
            or 0
        )

        event_rows = db.execute(
            select(AnalyticsEvent.event_name, func.count())
            .where(AnalyticsEvent.created_at >= since)
            .group_by(AnalyticsEvent.event_name)
        ).all()
        events = {str(name): int(cnt) for name, cnt in event_rows}

    engine.dispose()
    return {
        "window_days": max(1, days),
        "totals": {
            "users": int(total_users),
            "founding_members": int(founding_members),
            "family_profiles": int(family_profiles),
            "waitlist_total": sum(x["count"] for x in waitlist_summary),
            "briefs_sent_window": int(briefs_sent),
            "brief_clicks_window": int(brief_clicks),
        },
        "waitlist_by_product_country": waitlist_summary,
        "purchases_by_product_status": purchase_summary,
        "events_window": events,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only aggregated funnel metrics (no PII).")
    parser.add_argument("--days", type=int, default=30, help="Lookback window in days (default: 30)")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    args = parser.parse_args()

    report = collect_report(days=args.days)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
        return

    t = report["totals"]
    print(f"=== Funnel Report (last {report['window_days']} days, zero PII) ===")
    print(f"Users: {t['users']} | Founding Members: {t['founding_members']} | Family Profiles: {t['family_profiles']}")
    print(f"Waitlist Signups: {t['waitlist_total']}")
    for row in report["waitlist_by_product_country"]:
        print(f"  - {row['product_code']} ({row['country']}): {row['count']}")
    print("Purchases:")
    for row in report["purchases_by_product_status"]:
        print(f"  - {row['product_code']} [{row['status']}]: {row['count']}")
    print(f"Daily Briefs Sent: {t['briefs_sent_window']} | Brief Clicks: {t['brief_clicks_window']}")
    print("Events:")
    for k, v in sorted(report["events_window"].items()):
        print(f"  - {k}: {v}")


if __name__ == "__main__":
    main()
