#!/usr/bin/env python3
"""Read-only CLI for ClearPanchang first-party aggregate analytics (/api/analytics/summary).

Reads ANALYTICS_ADMIN_KEY silently from the environment or the repo's gitignored .env file.
Never prints secret values or PII.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_BASE_URL = "https://clearpanchang.com"
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENV_PATH = REPO_ROOT / ".env"


def load_env_file(env_path: Path) -> dict[str, str]:
    """Parse simple KEY=VALUE lines from a .env file without modifying os.environ."""
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def _sanitize_base_url(raw_url: str) -> str:
    clean = (raw_url or DEFAULT_BASE_URL).strip().rstrip("/")
    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid base URL: {clean!r}")
    return clean


def fetch_summary(base_url: str, admin_key: str, days: int, timeout: int = 20) -> dict[str, Any]:
    """Fetch aggregate zero-PII analytics summary from the backend API."""
    clean_base = _sanitize_base_url(base_url)
    query = urllib.parse.urlencode({"days": int(days)})
    url = f"{clean_base}/api/analytics/summary?{query}"
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Bearer {admin_key}",
            "Accept": "application/json",
            "User-Agent": "ClearPanchangAnalyticsCLI/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Unexpected response shape from analytics summary endpoint.")
        return payload


def _safe_text(val: Any) -> str:
    return re.sub(r"[\x00-\x1f\x7f]+", " ", str(val or "")).strip()


def _fmt_mapping_section(title: str, mapping: dict[str, Any], empty_text: str = "  (none)") -> list[str]:
    lines = [f"\n{title}"]
    if not mapping:
        lines.append(empty_text)
        return lines
    for key, val in mapping.items():
        lines.append(f"  {_safe_text(key)}: {_safe_text(val)}")
    return lines


def format_report(data: dict[str, Any], base_url: str) -> str:
    """Format an aggregate analytics summary dict as a clean human-readable report."""
    days = data.get("window_days", "?")
    unique_visitors = data.get("unique_visitors", 0)
    total_events = data.get("total_events", 0)
    accounts = data.get("accounts") or {}
    users_total = accounts.get("users_total", 0)
    family_profiles_total = accounts.get("family_profiles_total", 0)

    lines = [
        f"ClearPanchang Analytics — Last {days} day(s)",
        f"Source: {base_url.rstrip('/')}",
        "=" * 50,
        f"Unique visitors : {unique_visitors}",
        f"Total events    : {total_events}",
        f"Accounts (all)  : {users_total} users · {family_profiles_total} family profiles",
    ]

    events = data.get("events_by_name") or {}
    lines.append("\nEvents by Name")
    if not events:
        lines.append("  (none)")
    else:
        for name, stats in events.items():
            if isinstance(stats, dict):
                cnt = stats.get("count", 0)
                uniq = stats.get("unique_visitors", 0)
                lines.append(f"  {name:<24} {cnt:>5} events ({uniq} unique)")
            else:
                lines.append(f"  {name:<24} {stats}")

    traffic = data.get("traffic_sources") or {}
    lines.extend(_fmt_mapping_section("Referrers (ref_host)", traffic.get("ref_host") or {}))
    lines.extend(_fmt_mapping_section("UTM Sources (utm_source)", traffic.get("utm_source") or {}))
    lines.extend(_fmt_mapping_section("Devices", data.get("devices") or {}))

    lines.append("\nTop Routes (page_view)")
    top_routes = data.get("top_routes") or []
    if not top_routes:
        lines.append("  (none)")
    else:
        for item in top_routes:
            lines.append(f"  {item.get('route', '/'):<38} {item.get('count', 0):>5}")

    lines.append("\nTop Cities")
    top_cities = data.get("top_cities") or []
    if not top_cities:
        lines.append("  (none)")
    else:
        for item in top_cities:
            lines.append(f"  {item.get('city_slug', ''):<24} {item.get('count', 0):>5}")

    lines.extend(_fmt_mapping_section("Paywall Triggers", data.get("paywall_triggers") or {}))

    waitlist = data.get("waitlist_totals") or {}
    lines.extend(_fmt_mapping_section(f"Waitlist Signups (last {days}d)", waitlist.get("window") or {}))
    lines.extend(_fmt_mapping_section("Waitlist Signups (all time)", waitlist.get("all_time") or {}))

    lines.append("\nRecent Page Views (latest 25)")
    recent_visits = data.get("recent_visits") or []
    if not recent_visits:
        lines.append("  (none)")
    else:
        for item in recent_visits:
            if not isinstance(item, dict):
                continue
            ts = _safe_text(item.get("created_at"))
            anon = _safe_text(item.get("anon_short"))
            device = _safe_text(item.get("device") or "unknown")
            ref_host = _safe_text(item.get("ref_host") or "unknown")
            utm = _safe_text(item.get("utm_source"))
            ref_label = f"{ref_host} (utm={utm})" if utm else ref_host
            route = _safe_text(item.get("route") or "/")
            lines.append(f"  {ts:<20} | {anon:<8} | {device:<7} | {ref_label:<28} | {route}")

    return "\n".join(lines) + "\n"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only ClearPanchang first-party analytics summary CLI (zero PII)."
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Rolling lookback window in days (1–90, default: 7).",
    )
    parser.add_argument(
        "--base-url",
        default="",
        help=f"Override backend base URL (default: ANALYTICS_BASE_URL / APP_BASE_URL / {DEFAULT_BASE_URL}).",
    )
    parser.add_argument(
        "--env-file",
        default=str(DEFAULT_ENV_PATH),
        help="Path to .env file containing ANALYTICS_ADMIN_KEY (default: repo root .env).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print raw JSON response instead of formatted report.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.days < 1 or args.days > 90:
        print("Error: --days must be between 1 and 90.", file=sys.stderr)
        return 2

    env_values = load_env_file(Path(args.env_file))
    admin_key = (os.environ.get("ANALYTICS_ADMIN_KEY") or env_values.get("ANALYTICS_ADMIN_KEY") or "").strip()
    if len(admin_key) < 16:
        print(
            "ANALYTICS_ADMIN_KEY is missing or shorter than 16 characters.\n"
            "Setup:\n"
            "  1. Generate a key: openssl rand -hex 24\n"
            "  2. Add ANALYTICS_ADMIN_KEY in Render -> vedic-timing-api -> Environment and deploy.\n"
            f"  3. Save ANALYTICS_ADMIN_KEY=... in {args.env_file} (gitignored).",
            file=sys.stderr,
        )
        return 2

    base_url = (
        args.base_url
        or os.environ.get("ANALYTICS_BASE_URL")
        or env_values.get("ANALYTICS_BASE_URL")
        or os.environ.get("APP_BASE_URL")
        or env_values.get("APP_BASE_URL")
        or DEFAULT_BASE_URL
    )
    # Never point at localhost unintentionally unless user explicitly passed --base-url or ANALYTICS_BASE_URL
    if not args.base_url and not os.environ.get("ANALYTICS_BASE_URL") and not env_values.get("ANALYTICS_BASE_URL"):
        parsed_env = urllib.parse.urlparse(base_url)
        if parsed_env.hostname in ("localhost", "127.0.0.1"):
            base_url = DEFAULT_BASE_URL

    try:
        data = fetch_summary(base_url=base_url, admin_key=admin_key, days=args.days)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            print(
                f"Error (404): {base_url.rstrip('/')}/api/analytics/summary is disabled.\n"
                "Set ANALYTICS_ADMIN_KEY (16+ chars) in Render -> vedic-timing-api -> Environment and redeploy.",
                file=sys.stderr,
            )
            return 1
        if exc.code == 401:
            print(
                "Error (401): ANALYTICS_ADMIN_KEY in your local environment/.env does not match Render.",
                file=sys.stderr,
            )
            return 1
        print(f"Error ({exc.code}): Failed to fetch analytics summary.", file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"Network error contacting {base_url.rstrip('/')}: {exc.reason}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(data, indent=2))
    else:
        print(format_report(data, base_url=base_url), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
