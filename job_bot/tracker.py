"""Insert scored job matches directly into the job_applications table."""

import os
import sys

import psycopg2

DB_CONFIG = {
    "host": os.environ.get("MEMORY_DB_HOST", "localhost"),
    "port": int(os.environ.get("MEMORY_DB_PORT", "5433")),
    "dbname": os.environ.get("MEMORY_DB_NAME", "retavyn"),
    "user": os.environ.get("MEMORY_DB_USER", "claude"),
    "password": os.environ.get("MEMORY_DB_PASSWORD", "claude"),
}

DEFAULT_USER_ID = os.environ.get("DEFAULT_USER_ID", "")


def _format_analysis(job: dict) -> str:
    score = job.get("score", 0)
    summary = job.get("summary", "")
    skills = ", ".join(job.get("skills", []))
    red_flags = job.get("red_flags", "") or "None"

    lines = [
        f"**Bot Score:** {score}/10 (auto-scored by job-bot via Claude Haiku)",
        "",
        f"**Summary:** {summary}",
    ]
    if skills:
        lines += ["", f"**Matching Skills:** {skills}"]
    if red_flags.lower() != "none":
        lines += ["", f"**Flags:** {red_flags}"]
    return "\n".join(lines)


def track_matches(jobs: list[dict]) -> int:
    """Insert scored matches into job_applications. Returns count of newly tracked jobs."""
    if not jobs:
        return 0

    if not DEFAULT_USER_ID:
        print("[tracker] WARNING: DEFAULT_USER_ID not set — jobs will have no user_id", file=sys.stderr)

    try:
        conn = psycopg2.connect(**DB_CONFIG)
        print(f"[tracker] Connected to DB")
    except Exception as e:
        print(f"[tracker] DB connection failed: {e}", file=sys.stderr)
        return 0

    tracked = 0
    skipped = 0
    try:
        with conn.cursor() as cur:
            for job in jobs:
                url = job.get("url", "")
                if url:
                    cur.execute("SELECT id, salary_range FROM job_applications WHERE url = %s", (url,))
                    existing = cur.fetchone()
                    if existing:
                        salary = job.get("salary_range") or None
                        if salary and not existing[1]:
                            cur.execute(
                                "UPDATE job_applications SET salary_range = %s, updated_at = now() WHERE id = %s",
                                (salary, existing[0]),
                            )
                            print(f"[tracker] Updated salary for existing: {job['title']} @ {job['company']} → {salary}")
                        else:
                            print(f"[tracker] Already tracked, skipping: {job['title']} @ {job['company']}")
                        skipped += 1
                        continue

                analysis = _format_analysis(job)
                notes = f"Auto-tracked by job-bot (source: {job.get('source', 'unknown')}, score: {job.get('score', 0)}/10)"
                salary = job.get("salary_range") or None
                cur.execute(
                    "INSERT INTO job_applications (company, role, url, notes, job_description, analysis, salary_range, user_id) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                    (
                        job["company"],
                        job["title"],
                        url or None,
                        notes,
                        job.get("description", "") or None,
                        analysis,
                        salary,
                        DEFAULT_USER_ID or None,
                    ),
                )
                job_id = cur.fetchone()[0]
                tracked += 1
                print(f"[tracker] Tracked id={job_id}: {job['title']} @ {job['company']} ({job.get('score', 0)}/10)")

        conn.commit()
        print(f"[tracker] Done — {tracked} tracked, {skipped} skipped (already in pipeline)")
    except Exception as e:
        print(f"[tracker] Insert failed: {e}", file=sys.stderr)
        conn.rollback()
    finally:
        conn.close()

    return tracked
