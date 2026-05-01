"""Job board scrapers — Greenhouse, Lever, Ashby, RemoteOK."""

import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass
class Job:
    title: str
    company: str
    url: str
    description: str
    source: str
    location: str = ""


def _fetch_json(url: str, timeout: int = 10) -> dict | list | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "job-bot/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.load(resp)
    except Exception:
        return None


def scrape_greenhouse(company_slug: str) -> list[Job]:
    data = _fetch_json(
        f"https://boards-api.greenhouse.io/v1/boards/{company_slug}/jobs?content=true"
    )
    if not data or "jobs" not in data:
        return []
    jobs = []
    for j in data["jobs"]:
        title = j.get("title", "").strip()
        url = j.get("absolute_url", "").strip()
        if not title or not url:
            continue
        desc = re.sub(r"<[^>]+>", " ", j.get("content", ""))
        location = j.get("location", {}).get("name", "").strip()
        jobs.append(Job(
            title=title,
            company=j.get("departments", [{}])[0].get("name", company_slug) if j.get("departments") else company_slug,
            url=url,
            description=desc[:3000],
            source="greenhouse",
            location=location,
        ))
    return jobs


def scrape_lever(company_slug: str) -> list[Job]:
    data = _fetch_json(f"https://api.lever.co/v0/postings/{company_slug}?mode=json")
    if not data or not isinstance(data, list):
        return []
    jobs = []
    for j in data:
        title = j.get("text", "").strip()
        url = j.get("hostedUrl", "").strip()
        if not title or not url:
            continue
        desc = j.get("descriptionPlain", "") or re.sub(r"<[^>]+>", " ", j.get("description", ""))
        location = j.get("categories", {}).get("location", "").strip()
        jobs.append(Job(
            title=title,
            company=company_slug,
            url=url,
            description=desc[:3000],
            source="lever",
            location=location,
        ))
    return jobs


def scrape_ashby(company_slug: str) -> list[Job]:
    data = _fetch_json(
        f"https://api.ashbyhq.com/posting-public/jobPostings/{company_slug}"
    )
    if not data or "jobPostings" not in data:
        return []
    jobs = []
    for j in data["jobPostings"]:
        title = j.get("title", "").strip()
        job_id = j.get("id", "")
        url = j.get("jobUrl", "") or f"https://jobs.ashbyhq.com/{company_slug}/{job_id}"
        if not title or not url:
            continue
        desc = re.sub(r"<[^>]+>", " ", j.get("descriptionHtml", "") or "")
        jobs.append(Job(
            title=title,
            company=company_slug,
            url=url.strip(),
            description=desc[:3000],
            source="ashby",
        ))
    return jobs


def scrape_remotive() -> list[Job]:
    data = _fetch_json(
        "https://remotive.com/api/remote-jobs?category=devops-sysadmin&limit=100",
        timeout=15,
    )
    if not data or "jobs" not in data:
        print("[remotive] no data returned", file=sys.stderr)
        return []
    jobs = []
    for j in data["jobs"]:
        title = j.get("title", "").strip()
        url = j.get("url", "").strip()
        if not title or not url:
            continue
        desc = re.sub(r"<[^>]+>", " ", j.get("description", ""))
        jobs.append(Job(
            title=title,
            company=j.get("company_name", "").strip(),
            url=url,
            description=desc[:3000],
            source="remotive",
            location=j.get("candidate_required_location", "").strip(),
        ))
    print(f"[remotive] fetched {len(jobs)} jobs")
    return jobs


def scrape_remoteok() -> list[Job]:
    DEVOPS_TAGS = {"devops", "sre", "infrastructure", "platform", "cloud", "kubernetes", "terraform", "ops"}
    data = _fetch_json("https://remoteok.com/api", timeout=15)
    if not data or not isinstance(data, list):
        return []
    jobs = []
    for j in data:
        if not isinstance(j, dict) or "id" not in j:
            continue
        tags = {t.lower() for t in j.get("tags", [])}
        if not tags & DEVOPS_TAGS:
            continue
        title = j.get("position", "").strip()
        url = j.get("url", "").strip()
        if not title or not url:
            continue
        desc = re.sub(r"<[^>]+>", " ", j.get("description", ""))
        jobs.append(Job(
            title=title,
            company=j.get("company", "").strip(),
            url=url,
            description=desc[:3000],
            source="remoteok",
        ))
    return jobs



def scrape_all(
    greenhouse_slugs: list[str],
    lever_slugs: list[str],
    ashby_slugs: list[str],
) -> list[Job]:
    jobs: list[Job] = []
    for slug in greenhouse_slugs:
        jobs.extend(scrape_greenhouse(slug))
    for slug in lever_slugs:
        jobs.extend(scrape_lever(slug))
    for slug in ashby_slugs:
        jobs.extend(scrape_ashby(slug))
    jobs.extend(scrape_remotive())
    jobs.extend(scrape_remoteok())
    return jobs
