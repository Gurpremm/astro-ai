"""CLI / Render cron job entrypoint for sending local 6 AM Vedic daily morning briefs."""

from __future__ import annotations

import argparse
import json

from backend.db import SessionLocal, init_db
from backend.services.email_brief import send_due_daily_briefs


def main() -> None:
    parser = argparse.ArgumentParser(description="Send scheduled local morning briefs via Resend.")
    parser.add_argument("--dry-run", action="store_true", help="Render and log without calling external Resend API.")
    parser.add_argument("--force-hour", action="store_true", help="Send regardless of local 6 AM hour check.")
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        summary = send_due_daily_briefs(db, dry_run=args.dry_run, force_hour=args.force_hour)
        print(
            json.dumps(
                {k: v for k, v in summary.items() if k != "sample_html"},
                sort_keys=True,
            )
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
