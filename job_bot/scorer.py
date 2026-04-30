"""Score jobs via Claude Haiku against Matt's profile."""

import json
import os
import re
import urllib.error
import urllib.request

from .config import AUTO_DISQUALIFY, PROFILE, SCORE_THRESHOLD
from .scraper import Job

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")


def _is_disqualified(job: Job) -> bool:
    text = f"{job.title} {job.description}".lower()
    return any(kw in text for kw in AUTO_DISQUALIFY)


def _score_job(job: Job) -> dict:
    prompt = f"""Score this job opportunity for a senior DevOps/Platform engineer.

## Candidate Profile
{PROFILE}

## Job: {job.title} at {job.company}
Source: {job.source}
URL: {job.url}

{job.description[:3000]}

Return ONLY valid JSON (no markdown, no explanation):
{{
  "score": <integer 1-10>,
  "summary": "<2-3 sentence match summary>",
  "skills": ["<matching skill>", ...],
  "red_flags": "<concerns or None>"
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
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = json.load(resp)["content"][0]["text"]
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group())
    except Exception:
        pass
    return {"score": 0, "summary": "Scoring failed.", "skills": [], "red_flags": "Error"}


def score_jobs(jobs: list[Job]) -> list[dict]:
    """Filter and score jobs. Returns only those at or above SCORE_THRESHOLD, sorted descending."""
    results = []
    for job in jobs:
        if _is_disqualified(job):
            continue
        result = _score_job(job)
        score = result.get("score", 0)
        if score >= SCORE_THRESHOLD:
            results.append({
                "title": job.title,
                "company": job.company,
                "url": job.url,
                "source": job.source,
                **result,
            })
    return sorted(results, key=lambda x: x.get("score", 0), reverse=True)
