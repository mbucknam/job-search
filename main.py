import contextlib
import json
import os
import re
import sys
import urllib.request

# Load .env if present
_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(_env_path):
    with open(_env_path) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip())

import psycopg2
import psycopg2.extras
import psycopg2.pool
from mcp.server.fastmcp import FastMCP

DB_CONFIG = {
    "host": os.environ.get("MEMORY_DB_HOST", "localhost"),
    "port": int(os.environ.get("MEMORY_DB_PORT", "5433")),
    "dbname": os.environ.get("MEMORY_DB_NAME", "retavyn"),
    "user": os.environ.get("MEMORY_DB_USER", "claude"),
    "password": os.environ.get("MEMORY_DB_PASSWORD", "claude"),
}

EMBEDDING_PROVIDER = os.environ.get("EMBEDDING_PROVIDER", "").lower()
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
COHERE_API_KEY = os.environ.get("COHERE_API_KEY", "")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
EMBEDDING_DIM = 1024
_EMBED_MAX_CHARS = 20_000

mcp = FastMCP("job-search")

_pool: psycopg2.pool.ThreadedConnectionPool | None = None


def _get_pool() -> psycopg2.pool.ThreadedConnectionPool:
    global _pool
    if _pool is None:
        _pool = psycopg2.pool.ThreadedConnectionPool(1, 5, **DB_CONFIG)
    return _pool


@contextlib.contextmanager
def get_conn():
    pool = _get_pool()
    conn = pool.getconn()
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn)


def ensure_schema():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS job_applications (
                    id              serial PRIMARY KEY,
                    created_at      timestamptz DEFAULT now(),
                    updated_at      timestamptz DEFAULT now(),
                    company         text NOT NULL,
                    role            text NOT NULL,
                    url             text,
                    status          text DEFAULT 'researching',
                    notes           text,
                    job_description text
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS job_interactions (
                    id               serial PRIMARY KEY,
                    created_at       timestamptz DEFAULT now(),
                    application_id   integer REFERENCES job_applications(id) ON DELETE CASCADE,
                    interaction_type text,
                    contact_name     text,
                    notes            text
                )
            """)
        conn.commit()


# ---------------------------------------------------------------------------
# Shared helpers (duplicated from retavyn — both servers hit the same DB)
# ---------------------------------------------------------------------------

def embed_text(text: str, input_type: str = "search_document") -> list[float] | None:
    if EMBEDDING_PROVIDER == "openai" and OPENAI_API_KEY:
        payload = json.dumps({
            "model": "text-embedding-3-small",
            "input": text[:_EMBED_MAX_CHARS],
            "dimensions": EMBEDDING_DIM,
        }).encode()
        req = urllib.request.Request(
            "https://api.openai.com/v1/embeddings",
            data=payload,
            headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.load(resp)["data"][0]["embedding"]

    if EMBEDDING_PROVIDER == "cohere" and COHERE_API_KEY:
        payload = json.dumps({
            "model": "embed-english-v3.0",
            "texts": [text],
            "input_type": input_type,
            "embedding_types": ["float"],
        }).encode()
        req = urllib.request.Request(
            "https://api.cohere.ai/v2/embed",
            data=payload,
            headers={"Authorization": f"Bearer {COHERE_API_KEY}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.load(resp)["embeddings"]["float"][0]

    return None


def _format_memory(row: dict) -> str:
    ts = row["created_at"].strftime("%Y-%m-%d %H:%M")
    updated = ""
    if row.get("updated_at") and row["updated_at"] != row["created_at"]:
        updated = f", updated {row['updated_at'].strftime('%Y-%m-%d %H:%M')}"
    return f"## [{row['category']}] (id={row['id']}, {ts}{updated})\n{row['content']}"


def _recall_memories(query: str, limit: int = 5) -> str:
    """Search retavyn's memories table. Used by draft_cover_letter."""
    query_vec = embed_text(query, input_type="search_query") if query else None

    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                if query and query_vec is not None:
                    cur.execute(
                        """
                        SELECT id, created_at, updated_at, category, content,
                          COALESCE(1 - (embedding <=> %s::vector), 0) * 0.6
                          + ts_rank(search_vector, websearch_to_tsquery('english', %s)) * 0.4 AS score
                        FROM memories
                        ORDER BY score DESC
                        LIMIT %s
                        """,
                        [query_vec, query, limit],
                    )
                elif query:
                    cur.execute(
                        """
                        SELECT id, created_at, updated_at, category, content,
                          ts_rank(search_vector, websearch_to_tsquery('english', %s)) AS score
                        FROM memories
                        ORDER BY score DESC, created_at DESC
                        LIMIT %s
                        """,
                        [query, limit],
                    )
                else:
                    cur.execute(
                        "SELECT id, created_at, updated_at, category, content "
                        "FROM memories ORDER BY created_at DESC LIMIT %s",
                        [limit],
                    )
                rows = cur.fetchall()
    except psycopg2.errors.UndefinedTable:
        return "No memories found (retavyn has not been set up — run retavyn setup to enable cover letter drafting)."

    if not rows:
        return "No memories found."
    return "\n\n---\n\n".join(_format_memory(row) for row in rows)


def _claude_chat(prompt: str, max_tokens: int = 600, model: str = "claude-haiku-4-5-20251001") -> str:
    payload = json.dumps({
        "model": model,
        "max_tokens": max_tokens,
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
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)["content"][0]["text"]


# ---------------------------------------------------------------------------
# Job resolver
# ---------------------------------------------------------------------------

def _resolve_job(ref: str) -> tuple[int, str]:
    """Return (id, 'Role at Company') for a numeric id or company/role name.

    Raises ValueError with a user-facing message if the ref is ambiguous or not found.
    """
    ref = ref.strip()
    if ref.isdigit():
        job_id = int(ref)
        with get_conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT id, company, role FROM job_applications WHERE id = %s", (job_id,))
                row = cur.fetchone()
        if not row:
            raise ValueError(f"Job id={job_id} not found.")
        return row["id"], f"{row['role']} at {row['company']}"

    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT id, company, role FROM job_applications "
                "WHERE company ILIKE %s OR role ILIKE %s "
                "ORDER BY updated_at DESC",
                (f"%{ref}%", f"%{ref}%"),
            )
            rows = cur.fetchall()

    if not rows:
        raise ValueError(f"No job found matching '{ref}'.")
    if len(rows) > 1:
        matches = ", ".join(f"id={r['id']} ({r['role']} at {r['company']})" for r in rows)
        raise ValueError(f"'{ref}' matches multiple jobs — be more specific or use the id: {matches}")
    return rows[0]["id"], f"{rows[0]['role']} at {rows[0]['company']}"


# ---------------------------------------------------------------------------
# MCP tools
# ---------------------------------------------------------------------------

@mcp.tool()
def track_job(
    company: str,
    role: str,
    url: str = "",
    notes: str = "",
    job_description: str = "",
) -> str:
    """Track a new job application or opportunity.

    Args:
        company: Company name.
        role: Job title / role name.
        url: Link to the job posting.
        notes: Free-form notes about the role or company.
        job_description: Full job description text (paste from the posting — used for cover letters).
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO job_applications (company, role, url, notes, job_description) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (company, role, url or None, notes or None, job_description or None),
            )
            job_id = cur.fetchone()[0]
        conn.commit()
    return f"Tracked job id={job_id}: {role} at {company} (status=researching)"


@mcp.tool()
def update_job(
    job_ref: str,
    status: str = "",
    notes: str = "",
    job_description: str = "",
) -> str:
    """Update a job application's status, notes, or job description.

    Valid statuses: researching, applied, screening, interview, offer, rejected, withdrawn.

    Args:
        job_ref: The job ID (e.g. "3") or a company/role name (e.g. "Acme Corp").
        status: New status (leave empty to keep current).
        notes: Updated notes (leave empty to keep current).
        job_description: Updated job description text (leave empty to keep current).
    """
    if not any([status, notes, job_description]):
        return "Nothing to update — provide at least one of: status, notes, job_description."

    try:
        job_id, _ = _resolve_job(job_ref)
    except ValueError as e:
        return str(e)

    sets = ["updated_at = now()"]
    params: list = []
    if status:
        sets.append("status = %s")
        params.append(status)
    if notes:
        sets.append("notes = %s")
        params.append(notes)
    if job_description:
        sets.append("job_description = %s")
        params.append(job_description)
    params.append(job_id)

    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"UPDATE job_applications SET {', '.join(sets)} WHERE id = %s "
                "RETURNING id, company, role, status",
                params,
            )
            row = cur.fetchone()
        conn.commit()

    if row:
        return f"Updated job id={row['id']}: {row['role']} at {row['company']} → status={row['status']}"
    return f"Job id={job_id} not found."


@mcp.tool()
def log_interaction(
    job_ref: str,
    interaction_type: str,
    notes: str = "",
    contact_name: str = "",
) -> str:
    """Log an interaction for a job application.

    Args:
        job_ref: The job ID (e.g. "3") or a company/role name (e.g. "Acme Corp").
        interaction_type: One of: application, phone_screen, interview, follow_up, offer, rejection, contact.
        notes: What happened, what was discussed, next steps.
        contact_name: Name of the person you spoke with.
    """
    try:
        job_id, _ = _resolve_job(job_ref)
    except ValueError as e:
        return str(e)

    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT company, role FROM job_applications WHERE id = %s", (job_id,))
            job = cur.fetchone()
            if not job:
                return f"Job id={job_id} not found."
            cur.execute(
                "INSERT INTO job_interactions (application_id, interaction_type, notes, contact_name) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (job_id, interaction_type, notes or None, contact_name or None),
            )
            interaction_id = cur.fetchone()["id"]
        conn.commit()
    return f"Logged {interaction_type} (id={interaction_id}) for {job['role']} at {job['company']}"


@mcp.tool()
def job_pipeline(status: str = "") -> str:
    """View the job application pipeline, optionally filtered by status.

    Args:
        status: Filter by status (researching/applied/screening/interview/offer/rejected/withdrawn).
                Leave empty to see all applications.
    """
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            if status:
                cur.execute(
                    "SELECT id, company, role, status, url, notes, created_at, updated_at "
                    "FROM job_applications WHERE status = %s ORDER BY updated_at DESC",
                    (status,),
                )
            else:
                cur.execute(
                    "SELECT id, company, role, status, url, notes, created_at, updated_at "
                    "FROM job_applications ORDER BY updated_at DESC"
                )
            jobs = cur.fetchall()

            if not jobs:
                return "No job applications found."

            lines = [f"## Job Pipeline ({len(jobs)} application{'s' if len(jobs) != 1 else ''})\n"]
            for job in jobs:
                cur.execute(
                    "SELECT interaction_type, contact_name, notes, created_at "
                    "FROM job_interactions WHERE application_id = %s ORDER BY created_at DESC LIMIT 1",
                    (job["id"],),
                )
                last = cur.fetchone()
                last_str = ""
                if last:
                    who = f" with {last['contact_name']}" if last["contact_name"] else ""
                    when = last["created_at"].strftime("%Y-%m-%d")
                    last_str = f"\n    Last: {last['interaction_type']}{who} on {when}"
                    if last["notes"]:
                        last_str += f" — {last['notes'][:80]}"
                url_str = f" ({job['url']})" if job["url"] else ""
                notes_str = f"\n    Notes: {job['notes'][:100]}" if job["notes"] else ""
                updated = job["updated_at"].strftime("%Y-%m-%d")
                lines.append(
                    f"**[{job['status'].upper()}] id={job['id']} — {job['role']} @ {job['company']}**{url_str}"
                    f"\n    Updated: {updated}{last_str}{notes_str}"
                )

    return "\n\n".join(lines)


@mcp.tool()
def job_followup_needed(days: int = 7) -> str:
    """Show active applications that haven't had any interaction in N days.

    Use this as a daily check: "what needs attention today?"

    Args:
        days: Flag applications with no interaction in this many days (default 7).
    """
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    ja.id, ja.company, ja.role, ja.status, ja.updated_at,
                    max(ji.created_at) AS last_interaction
                FROM job_applications ja
                LEFT JOIN job_interactions ji ON ji.application_id = ja.id
                WHERE ja.status IN ('applied', 'screening', 'interview')
                GROUP BY ja.id, ja.company, ja.role, ja.status, ja.updated_at
                HAVING max(ji.created_at) < now() - make_interval(days => %s)
                    OR max(ji.created_at) IS NULL
                ORDER BY last_interaction ASC NULLS FIRST
                """,
                (days,),
            )
            rows = cur.fetchall()

    if not rows:
        return f"No active applications need follow-up (threshold: {days} days). You're on top of it."

    lines = [f"## Follow-up Needed ({len(rows)} application{'s' if len(rows) != 1 else ''}, >{days} days since last contact)\n"]
    for row in rows:
        last = row["last_interaction"]
        last_str = last.strftime("%Y-%m-%d") if last else "never"
        lines.append(
            f"- id={row['id']} **{row['role']} @ {row['company']}** [{row['status']}] — last interaction: {last_str}"
        )
    return "\n".join(lines)


_COVER_LETTER_SYSTEM = """\
You are writing a cover letter for a senior DevOps/infrastructure engineer.
Use the provided background stories directly — don't genericize them.
Match specific stories to specific job requirements.
Write in first person, professional but not stiff.
3-4 paragraphs. No "Dear Hiring Manager" boilerplate — start with a strong opening.
End with a confident closing that invites a conversation."""


@mcp.tool()
def draft_cover_letter(
    job_id_or_description: str,
    company: str = "",
    role: str = "",
) -> str:
    """Draft a tailored cover letter using background stories from retavyn memory.

    Searches retavyn memories for stories relevant to the job requirements,
    then uses Claude Sonnet to synthesize them into a polished cover letter.

    Args:
        job_id_or_description: Either a numeric job ID (e.g. "42") to pull the stored job
            description, OR paste the raw job description text directly.
        company: Company name (auto-filled if using a job_id).
        role: Job title (auto-filled if using a job_id).
    """
    jd = ""
    if job_id_or_description.strip().isdigit():
        job_id = int(job_id_or_description.strip())
        with get_conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    "SELECT company, role, job_description FROM job_applications WHERE id = %s",
                    (job_id,),
                )
                row = cur.fetchone()
        if not row:
            return f"Job id={job_id} not found."
        if not row["job_description"]:
            return (
                f"Job id={job_id} ({row['role']} at {row['company']}) has no job description stored. "
                f"Run update_job({job_id}, job_description='...') first, or pass the JD text directly."
            )
        jd = row["job_description"]
        company = company or row["company"]
        role = role or row["role"]
    else:
        jd = job_id_or_description.strip()
        if not jd:
            return "Provide either a job_id or paste the job description text."

    search_queries = [
        f"{role} {company} infrastructure Kubernetes Terraform GCP cloud platform",
        "led project migration production deployment team ownership",
        "security incident SMTP takeover government contracting compliance",
        "reduced improved automated cost savings reliability performance",
    ]

    story_sections: list[str] = []
    seen_ids: set[int] = set()
    for q in search_queries:
        results_text = _recall_memories(query=q, limit=5)
        if results_text == "No memories found.":
            continue
        for block in results_text.split("\n\n---\n\n"):
            m = re.search(r'\(id=(\d+)', block)
            if m:
                mid = int(m.group(1))
                if mid not in seen_ids:
                    seen_ids.add(mid)
                    story_sections.append(block.strip())

    if not story_sections:
        return "No relevant background stories found in retavyn. Check that memories are stored and embeddings are current."

    stories_text = "\n\n---\n\n".join(story_sections)
    target = f"{role} at {company}" if (role and company) else (role or company or "this role")

    prompt = f"""I'm applying for the position of {target}.

JOB DESCRIPTION:
{jd}

BACKGROUND STORIES FROM MY MEMORY STORE (use the most relevant ones):
{stories_text}

Write a tailored cover letter using the above. Match specific stories to specific requirements in the JD.
After the letter, add a brief "## Stories Used" section listing which memories you drew from (id and 5-word description each).
"""
    return _claude_chat(prompt, max_tokens=1200, model="claude-sonnet-4-6")


@mcp.tool()
def draft_resume(
    job_id_or_description: str,
    company: str = "",
    role: str = "",
) -> str:
    """Draft tailored resume content using background stories from retavyn memory.

    Searches retavyn memories for experience relevant to the job requirements,
    then uses Claude Sonnet to synthesize prioritized content to drop into your existing resume.

    Args:
        job_id_or_description: Either a numeric job ID or company name to pull the stored job
            description, OR paste the raw job description text directly.
        company: Company name (auto-filled if using a job_id).
        role: Job title (auto-filled if using a job_id).
    """
    jd = ""
    ref = job_id_or_description.strip()
    if ref.isdigit() or not ref:
        try:
            job_id, _ = _resolve_job(ref) if ref else (None, None)
        except ValueError as e:
            return str(e)
        if job_id:
            with get_conn() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(
                        "SELECT company, role, job_description FROM job_applications WHERE id = %s",
                        (job_id,),
                    )
                    row = cur.fetchone()
            if not row:
                return f"Job id={job_id} not found."
            if not row["job_description"]:
                return (
                    f"Job id={job_id} ({row['role']} at {row['company']}) has no job description stored. "
                    f"Run update_job first, or pass the JD text directly."
                )
            jd = row["job_description"]
            company = company or row["company"]
            role = role or row["role"]
    else:
        try:
            job_id, _ = _resolve_job(ref)
            with get_conn() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(
                        "SELECT company, role, job_description FROM job_applications WHERE id = %s",
                        (job_id,),
                    )
                    row = cur.fetchone()
            if row and row["job_description"]:
                jd = row["job_description"]
                company = company or row["company"]
                role = role or row["role"]
            elif row:
                return (
                    f"{row['role']} at {row['company']} has no job description stored. "
                    f"Run update_job first, or pass the JD text directly."
                )
        except ValueError:
            jd = ref

    if not jd:
        return "Provide either a job ID, company name, or paste the job description text."

    search_queries = [
        f"{role} {company} infrastructure Kubernetes Terraform GCP cloud platform",
        "led owned built managed infrastructure platform team project",
        "cost savings reliability performance improvement automation results",
        "security incident compliance audit government contracting",
        "career history experience background employment",
    ]

    story_sections: list[str] = []
    seen_ids: set[int] = set()
    for q in search_queries:
        results_text = _recall_memories(query=q, limit=6)
        if results_text == "No memories found.":
            continue
        for block in results_text.split("\n\n---\n\n"):
            m = re.search(r'\(id=(\d+)', block)
            if m:
                mid = int(m.group(1))
                if mid not in seen_ids:
                    seen_ids.add(mid)
                    story_sections.append(block.strip())

    if not story_sections:
        return "No relevant background stories found in retavyn. Check that memories are stored and embeddings are current."

    stories_text = "\n\n---\n\n".join(story_sections)
    target = f"{role} at {company}" if (role and company) else (role or company or "this role")

    prompt = f"""I'm preparing resume content for the position of {target}.

JOB DESCRIPTION:
{jd}

BACKGROUND STORIES AND EXPERIENCE FROM MY MEMORY STORE:
{stories_text}

Produce two things:
1. A tailored summary (2-3 sentences) that frames my background specifically for this role.
2. A prioritized list of bullet points drawn from the memories above — the most relevant experience for this role, with real specifics (exact numbers, project names, technologies). Omit anything that doesn't map to this role.

This content will be dropped into an existing resume template, not used as a standalone document.
After the content, add a brief "## Memories Used" section listing which memories you drew from (id and 5-word description each).
"""
    return _claude_chat(prompt, max_tokens=2000, model="claude-sonnet-4-6")


if __name__ == "__main__":
    ensure_schema()
    mcp.run()
