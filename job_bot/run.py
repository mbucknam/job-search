#!/usr/bin/env python3
"""Daily job bot — scrape ATS boards + RSS, score via Claude, send digest."""

import argparse
import datetime
import json
import os
import sys

from .config import ASHBY_COMPANIES, GREENHOUSE_COMPANIES, LEVER_COMPANIES, SCORE_LIMIT, WORKDAY_COMPANIES
from .digest import print_digest, send_ntfy, send_slack
from .scraper import scrape_all
from .scorer import score_jobs
from .tracker import track_matches

# Seen-URL state file — persisted across CI runs via GitLab cache
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEEN_FILE = os.path.join(_REPO_ROOT, ".seen_urls.json")
RUN_LOG = os.path.join(_REPO_ROOT, "run_log.jsonl")


def _write_run_log(scored: list[dict], notified: list[dict], saved: list[dict]) -> None:
    notified_urls = {j["url"] for j in notified}
    saved_urls = {j["url"] for j in saved}
    entry = {
        "ts": datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "scored": [
            {
                "title": j["title"],
                "company": j["company"],
                "url": j["url"],
                "score": j.get("score"),
                "notified": j["url"] in notified_urls,
                "saved": j["url"] in saved_urls,
            }
            for j in scored
        ],
    }
    try:
        with open(RUN_LOG, "a") as f:
            f.write(json.dumps(entry) + "\n")
        print(f"[log] Run logged to {RUN_LOG}")
    except Exception as e:
        print(f"[log] Failed to write run log: {e}", file=sys.stderr)


def _load_seen() -> set[str]:
    try:
        with open(SEEN_FILE) as f:
            return set(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def _save_seen(seen: set[str]) -> None:
    urls = sorted(seen)[-10_000:]  # cap at 10k to keep file size reasonable
    with open(SEEN_FILE, "w") as f:
        json.dump(urls, f)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, metavar="N", help="Cap jobs scored to N (for test runs)")
    args = parser.parse_args()

    print(
        f"Scraping {len(GREENHOUSE_COMPANIES)} Greenhouse + "
        f"{len(LEVER_COMPANIES)} Lever + "
        f"{len(ASHBY_COMPANIES)} Ashby + "
        f"{len(WORKDAY_COMPANIES)} Workday companies + Remotive + RemoteOK..."
    )

    all_jobs = scrape_all(GREENHOUSE_COMPANIES, LEVER_COMPANIES, ASHBY_COMPANIES, WORKDAY_COMPANIES)
    print(f"Found {len(all_jobs)} total jobs across all sources")

    seen = _load_seen()
    new_jobs = [j for j in all_jobs if j.url and j.url not in seen]
    print(f"{len(new_jobs)} new (unseen)")

    # Mark all fetched URLs as seen before scoring so we don't re-score on retry
    seen.update(j.url for j in all_jobs if j.url)
    _save_seen(seen)

    if not new_jobs:
        print("Nothing new today. Done.")
        return

    print(f"Scoring new jobs via Claude Haiku...")
    matches = score_jobs(new_jobs, limit=args.limit if args.limit is not None else SCORE_LIMIT)
    print(f"{len(matches)} jobs scored at threshold or above")

    print_digest(matches)

    newly_tracked = track_matches(matches) if matches else []
    print(f"{len(newly_tracked)} new job(s) added to pipeline")

    if newly_tracked:
        if send_ntfy(newly_tracked):
            print("ntfy notification sent.")
        elif os.environ.get("NTFY_TOPIC"):
            print("ntfy delivery failed.", file=sys.stderr)

        if send_slack(newly_tracked):
            print("Slack digest sent.")
        elif os.environ.get("SLACK_WEBHOOK_URL"):
            print("Slack delivery failed.", file=sys.stderr)

        if not os.environ.get("NTFY_TOPIC") and not os.environ.get("SLACK_WEBHOOK_URL"):
            print("No delivery channel configured. Set NTFY_TOPIC or SLACK_WEBHOOK_URL as CI variables.")
    elif matches:
        print("All matches already in pipeline — no notification sent.")

    _write_run_log(matches, newly_tracked, newly_tracked)


if __name__ == "__main__":
    main()
