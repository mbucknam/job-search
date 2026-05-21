"""Score jobs via Claude Haiku against Matt's profile."""

import json
import os
import re
import signal
import sys
import urllib.error
import urllib.request

_API_TIMEOUT = 45  # hard wall-clock timeout per Anthropic call


def _timeout_handler(signum, frame):
    raise TimeoutError("Anthropic API call timed out")

from .config import AUTO_DISQUALIFY, PROFILE, SCORE_THRESHOLD, TITLE_EXCLUDE_KEYWORDS, TITLE_KEYWORDS
from .scraper import Job

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")


def _is_disqualified(job: Job) -> bool:
    text = f"{job.title} {job.description}".lower()
    return any(kw in text for kw in AUTO_DISQUALIFY)


def _title_matches(title: str) -> bool:
    t = title.lower()
    if any(kw in t for kw in TITLE_EXCLUDE_KEYWORDS):
        return False
    return any(kw in t for kw in TITLE_KEYWORDS)


def _score_job(job: Job) -> dict:
    location_line = f"Location: {job.location}" if job.location else "Location: not specified"
    prompt = f"""Score this job opportunity for a senior DevOps/Platform engineer.

## Candidate Profile
{PROFILE}

## Scale Calibration — penalize heavily (2-3 points) for hyper-scale infra roles
The candidate owns infrastructure FOR a company's product (GKE clusters, Cloud Run, CI/CD, Terraform at 17-project scale).
He is NOT an engineer who builds the clouds or data platforms that other companies run on.
Score down 2-3 points if the role shows these signals:
- "Fleet management" at cloud-provider or platform-vendor scale
- "O(billions) of resources" or similar hyper-scale language
- "Compute efficiency," "utilization targets," "gross margin impact" at infrastructure level
- Distributed systems engineering across AWS + GCP + Azure simultaneously as the core product
- Principal/Staff IC roles at Databricks, AWS, Google, Meta, Microsoft, or Apple infra teams where the role IS the cloud product
- "Lowest-dependency systems," "bootstrap the platform," "control plane" at vendor scale
Rule of thumb: if the company sells compute/data infrastructure TO other companies and this role is core to that product, score it 1-4.
Do NOT apply this penalty to senior DevOps/SRE roles at SaaS companies that merely USE cloud infrastructure.

## Job: {job.title} at {job.company}
Source: {job.source}
URL: {job.url}
{location_line}

{job.description[:3000]}

Return ONLY valid JSON (no markdown, no explanation):
{{
  "score": <integer 1-10>,
  "summary": "<2-3 sentence match summary>",
  "skills": ["<matching skill>", ...],
  "red_flags": "<concerns or None>",
  "salary_range": "<e.g. '$150k-$180k' if explicitly stated in the posting, otherwise null>"
}}"""

    payload = json.dumps({
        "model": "claude-haiku-4-5-20251001",
        "max_tokens": 400,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=payload,
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    old_handler = signal.signal(signal.SIGALRM, _timeout_handler)
    signal.alarm(_API_TIMEOUT)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = json.load(resp)["content"][0]["text"]
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group())
        print(f"  [score] Unexpected response for {job.title} @ {job.company}: {text[:200]}", file=sys.stderr)
    except TimeoutError:
        print(f"  [score] Timeout ({_API_TIMEOUT}s) scoring {job.title} @ {job.company}", file=sys.stderr)
    except urllib.error.HTTPError as e:
        print(f"  [score] HTTP {e.code} scoring {job.title} @ {job.company}: {e.read().decode()[:200]}", file=sys.stderr)
    except urllib.error.URLError as e:
        print(f"  [score] Network error scoring {job.title} @ {job.company}: {e.reason}", file=sys.stderr)
    except Exception as e:
        print(f"  [score] Failed to score {job.title} @ {job.company}: {e}", file=sys.stderr)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)
    return {"score": 0, "summary": "Scoring failed.", "skills": [], "red_flags": "Error"}


def score_jobs(jobs: list[Job], limit: int | None = None) -> list[dict]:
    """Filter and score jobs. Returns only those at or above SCORE_THRESHOLD, sorted descending."""
    if not ANTHROPIC_API_KEY:
        print("ERROR: ANTHROPIC_API_KEY not set — all scoring will fail", file=sys.stderr)

    candidates = [j for j in jobs if _title_matches(j.title) and not _is_disqualified(j)]
    print(f"{len(candidates)} jobs pass title+disqualify filter (from {len(jobs)} new)")

    if limit is not None:
        candidates = candidates[:limit]
        print(f"Capped to {limit} for this run")

    results = []
    for job in candidates:
        result = _score_job(job)
        score = result.get("score", 0)
        flag = "✓" if score >= SCORE_THRESHOLD else "✗"
        print(f"  {flag} [{score}/10] {job.title} @ {job.company}")
        if score >= SCORE_THRESHOLD:
            results.append({
                "title": job.title,
                "company": job.company,
                "url": job.url,
                "source": job.source,
                "description": job.description,
                "location": job.location,
                **result,
            })
    return sorted(results, key=lambda x: x.get("score", 0), reverse=True)
