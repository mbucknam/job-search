"""Format and deliver the daily job digest via Slack, ntfy.sh, or stdout."""

import json
import os
import sys
import time
import urllib.error
import urllib.request

SLACK_WEBHOOK_URL = os.environ.get("SLACK_WEBHOOK_URL", "")
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "")


def _slack_blocks(job: dict) -> list:
    score = job.get("score", 0)
    bar = "█" * score + "░" * (10 - score)
    skills = ", ".join(job.get("skills", [])) or "—"
    red_flags = job.get("red_flags", "None") or "None"
    return [
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": (
                    f"*<{job['url']}|{job['title']} @ {job['company']}>*\n"
                    f"`{bar}` {score}/10 · {job['source']}\n"
                    f"{job.get('summary', '')}"
                ),
            },
        },
        {
            "type": "context",
            "elements": [
                {"type": "mrkdwn", "text": f"Skills: {skills}"},
                {"type": "mrkdwn", "text": f"Flags: {red_flags}"},
            ],
        },
        {"type": "divider"},
    ]


def send_slack(jobs: list[dict]) -> bool:
    if not SLACK_WEBHOOK_URL or not jobs:
        return False

    blocks: list = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f":briefcase: Job Digest — {len(jobs)} new match{'es' if len(jobs) != 1 else ''}",
            },
        }
    ]
    for job in jobs:
        blocks.extend(_slack_blocks(job))

    payload = json.dumps({"blocks": blocks}).encode()
    req = urllib.request.Request(
        SLACK_WEBHOOK_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status == 200
    except urllib.error.HTTPError as e:
        print(f"[slack] HTTP {e.code}: {e.read().decode()[:200]}", file=sys.stderr)
    except Exception as e:
        print(f"[slack] {e}", file=sys.stderr)
    return False


_NTFY_BODY_LIMIT = 4096
_NTFY_TITLE_LIMIT = 255


def _send_ntfy_one(job: dict) -> bool:
    score = job.get("score", 0)
    summary = job.get("summary", "")
    skills = ", ".join(job.get("skills", [])) or ""
    flags = job.get("red_flags", "") or ""
    salary = job.get("salary_range", "") or ""

    body_lines = [summary]
    if salary:
        body_lines.append(f"Salary: {salary}")
    if skills:
        body_lines.append(f"Skills: {skills}")
    if flags and flags.lower() != "none":
        body_lines.append(f"Flags: {flags}")

    body_text = "\n".join(body_lines).strip()
    body_bytes = body_text.encode()
    if len(body_bytes) > _NTFY_BODY_LIMIT:
        body_bytes = body_text.encode()[:_NTFY_BODY_LIMIT - 1] + b"…".encode()

    db_id = job.get("db_id")
    id_prefix = f"#{db_id} " if db_id else ""
    raw_title = f"{id_prefix}[{score}/10] {job['company']} - {job['title']}"
    title = raw_title[:_NTFY_TITLE_LIMIT]
    req = urllib.request.Request(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=body_bytes,
        headers={
            "Title": title,
            "Priority": "default",
            "Tags": "briefcase",
            "Click": job.get("url", "https://claude.ai"),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status == 200
    except urllib.error.HTTPError as e:
        print(f"[ntfy] HTTP {e.code} for {job['title']}: {e.read().decode()[:200]}", file=sys.stderr)
    except Exception as e:
        print(f"[ntfy] {e}", file=sys.stderr)
    return False


def send_ntfy(jobs: list[dict]) -> bool:
    if not NTFY_TOPIC or not jobs:
        return False

    sent = 0
    for i, job in enumerate(jobs):
        if i > 0:
            time.sleep(2)
        if _send_ntfy_one(job):
            sent += 1
        else:
            print(f"[ntfy] Failed to send notification for {job['title']}", file=sys.stderr)

    print(f"[ntfy] Sent {sent}/{len(jobs)} notifications")
    return sent > 0


def print_digest(jobs: list[dict]) -> None:
    if not jobs:
        print("No new matches today.")
        return
    print(f"\n{'='*60}")
    print(f"Job Digest — {len(jobs)} match{'es' if len(jobs) != 1 else ''}")
    print(f"{'='*60}\n")
    for job in jobs:
        score = job.get("score", 0)
        bar = "█" * score + "░" * (10 - score)
        print(f"[{bar}] {score}/10  {job['title']} @ {job['company']}")
        print(f"  {job['url']}")
        print(f"  {job.get('summary', '')}")
        skills = ", ".join(job.get("skills", []))
        if skills:
            print(f"  Skills: {skills}")
        red_flags = job.get("red_flags", "")
        if red_flags and red_flags.lower() not in ("none", ""):
            print(f"  Flags:  {red_flags}")
        print(f"  Source: {job['source']}")
        print()
