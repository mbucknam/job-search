import base64
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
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

import jwt
import psycopg2
import psycopg2.extras
import psycopg2.pool
from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route

DB_CONFIG = {
    "host": os.environ.get("MEMORY_DB_HOST", "localhost"),
    "port": int(os.environ.get("MEMORY_DB_PORT", "5433")),
    "dbname": os.environ.get("MEMORY_DB_NAME", "retavyn"),
    "user": os.environ.get("MEMORY_DB_USER", "claude"),
    "password": os.environ.get("MEMORY_DB_PASSWORD", "claude"),
}

EMBEDDING_PROVIDER = os.environ.get("EMBEDDING_PROVIDER", "").lower()
OPENAI_API_KEY     = os.environ.get("OPENAI_API_KEY", "")
COHERE_API_KEY     = os.environ.get("COHERE_API_KEY", "")
ANTHROPIC_API_KEY  = os.environ.get("ANTHROPIC_API_KEY", "")
EMBEDDING_DIM      = 1024
_EMBED_MAX_CHARS   = 20_000

OAUTH_SECRET    = os.environ.get("OAUTH_SECRET", "")
OAUTH_PASSWORD  = os.environ.get("OAUTH_PASSWORD", "")
OAUTH_ISSUER    = os.environ.get("JOB_SEARCH_ISSUER", "https://mcp-jobs.retavyn.com")
DEFAULT_USER_ID = os.environ.get("DEFAULT_USER_ID", "")

_TEMPLATE_DIR = os.path.dirname(os.path.abspath(__file__))
_AUTHORIZE_HTML = open(os.path.join(_TEMPLATE_DIR, "authorize.html")).read()
_CALLBACK_HTML  = open(os.path.join(_TEMPLATE_DIR, "callback.html")).read()

_auth_codes: dict = {}

_transport = os.environ.get("JOB_SEARCH_TRANSPORT", "stdio")
_mcp_kwargs: dict = {"name": "job-search", "streamable_http_path": "/mcp"}
if _transport in ("sse", "streamable-http"):
    _mcp_kwargs["host"] = "0.0.0.0"
    _mcp_kwargs["port"] = int(os.environ.get("JOB_SEARCH_PORT", "8766"))
mcp = FastMCP(**_mcp_kwargs)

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
            cur.execute("ALTER TABLE job_applications ADD COLUMN IF NOT EXISTS user_id text")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_job_applications_user_id ON job_applications (user_id)")
            cur.execute("ALTER TABLE job_applications ADD COLUMN IF NOT EXISTS analysis text")
            cur.execute("ALTER TABLE job_applications ADD COLUMN IF NOT EXISTS salary_range text")
            cur.execute("ALTER TABLE job_applications ADD COLUMN IF NOT EXISTS location text")
        conn.commit()


# ---------------------------------------------------------------------------
# OAuth 2.0 + PKCE endpoints (mirrors retavyn — shared users table)
# ---------------------------------------------------------------------------

def _cleanup_codes() -> None:
    now = time.time()
    for k in [k for k, v in _auth_codes.items() if v["expires"] < now]:
        del _auth_codes[k]


def _lookup_user_by_token(token: str) -> dict | None:
    """Look up a user by their rtv_ token. Returns {id, display_name} or None."""
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT id, display_name FROM users WHERE token_hash = %s", (token_hash,))
                return cur.fetchone()
    except psycopg2.errors.UndefinedTable:
        return None


def _get_user_id(ctx=None) -> str | None:
    """Extract user_id from MCP context (HTTP mode) or DEFAULT_USER_ID (stdio/CLI)."""
    if ctx is not None:
        try:
            return getattr(ctx.request_context.request.state, "user_id", None)
        except (AttributeError, ValueError):
            pass
    return DEFAULT_USER_ID or None


async def oauth_metadata(request: Request) -> JSONResponse:
    return JSONResponse({
        "issuer": OAUTH_ISSUER,
        "authorization_endpoint": f"{OAUTH_ISSUER}/authorize",
        "token_endpoint": f"{OAUTH_ISSUER}/token",
        "registration_endpoint": f"{OAUTH_ISSUER}/register",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
    })


async def protected_resource_metadata(request: Request) -> JSONResponse:
    return JSONResponse({
        "resource": OAUTH_ISSUER,
        "authorization_servers": [OAUTH_ISSUER],
        "bearer_methods_supported": ["header"],
    })


async def register_client(request: Request) -> JSONResponse:
    """Dynamic client registration (RFC 7591) — accept any client, echo back a client_id."""
    body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    client_id = body.get("client_id") or secrets.token_urlsafe(16)
    redirect_uris = body.get("redirect_uris", [])
    return JSONResponse({
        "client_id": client_id,
        "client_id_issued_at": int(time.time()),
        "redirect_uris": redirect_uris,
        "grant_types": ["authorization_code"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }, status_code=201)


async def authorize(request: Request) -> Response:
    params = dict(request.query_params)
    fields = {
        "state": params.get("state", ""),
        "client_id": params.get("client_id", ""),
        "redirect_uri": params.get("redirect_uri", ""),
        "code_challenge": params.get("code_challenge", ""),
        "code_challenge_method": params.get("code_challenge_method", "S256"),
        "error": "",
    }

    if request.method == "POST":
        form = await request.form()
        fields = {
            "state": form.get("state", ""),
            "client_id": form.get("client_id", ""),
            "redirect_uri": form.get("redirect_uri", ""),
            "code_challenge": form.get("code_challenge", ""),
            "code_challenge_method": form.get("code_challenge_method", "S256"),
            "error": "",
        }
        password = form.get("password", "")

        user = _lookup_user_by_token(password) if password else None
        if user is None:
            if not OAUTH_PASSWORD or not hmac.compare_digest(password, OAUTH_PASSWORD):
                fields["error"] = '<div class="error">Invalid token.</div>'
                return HTMLResponse(_AUTHORIZE_HTML.format(**fields, mascot=""), status_code=401)
            user_id = "default"
        else:
            user_id = user["id"]

        _cleanup_codes()
        code = secrets.token_urlsafe(32)
        _auth_codes[code] = {
            "challenge": fields["code_challenge"],
            "method": fields["code_challenge_method"],
            "redirect_uri": fields["redirect_uri"],
            "client_id": fields["client_id"],
            "user_id": user_id,
            "expires": time.time() + 300,
        }

        iss_encoded = OAUTH_ISSUER.replace(":", "%3A").replace("/", "%2F")
        location = f"{fields['redirect_uri']}?code={code}&iss={iss_encoded}"
        if fields["state"]:
            location += f"&state={fields['state']}"

        is_localhost = fields["redirect_uri"].startswith("http://localhost") or fields["redirect_uri"].startswith("http://127.0.0.1")
        if is_localhost:
            return HTMLResponse(_CALLBACK_HTML.format(callback_url=location))

        return RedirectResponse(location, status_code=302)

    return HTMLResponse(_AUTHORIZE_HTML.format(**fields, mascot=""))


async def token_endpoint(request: Request) -> Response:
    form = await request.form()

    if form.get("grant_type") != "authorization_code":
        return JSONResponse({"error": "unsupported_grant_type"}, status_code=400)

    code = form.get("code", "")
    code_verifier = form.get("code_verifier", "")
    redirect_uri = form.get("redirect_uri", "")

    stored = _auth_codes.pop(code, None)
    if not stored or stored["expires"] < time.time():
        return JSONResponse({"error": "invalid_grant"}, status_code=400)

    if stored["redirect_uri"] != redirect_uri:
        return JSONResponse({"error": "invalid_grant"}, status_code=400)

    digest = hashlib.sha256(code_verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    if not hmac.compare_digest(challenge, stored["challenge"]):
        return JSONResponse(
            {"error": "invalid_grant", "error_description": "PKCE verification failed"},
            status_code=400,
        )

    if not OAUTH_SECRET:
        return JSONResponse({"error": "server_error"}, status_code=500)

    resource = form.get("resource", OAUTH_ISSUER)
    now = int(time.time())
    access_token = jwt.encode(
        {"iss": OAUTH_ISSUER, "sub": stored.get("user_id", stored["client_id"]), "aud": resource, "iat": now, "exp": now + 30 * 86400},
        OAUTH_SECRET,
        algorithm="HS256",
    )

    return JSONResponse({
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": 30 * 86400,
        "scope": "",
    })


class OAuthMiddleware(BaseHTTPMiddleware):
    _PUBLIC = {"/.well-known/oauth-authorization-server", "/.well-known/oauth-protected-resource", "/authorize", "/token", "/register"}

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in self._PUBLIC:
            return await call_next(request)

        if not OAUTH_SECRET:
            return await call_next(request)

        auth = request.headers.get("authorization", "")
        if not auth.startswith("Bearer "):
            return Response(
                "Unauthorized",
                status_code=401,
                headers={"WWW-Authenticate": f'Bearer realm="{OAUTH_ISSUER}", resource_metadata="{OAUTH_ISSUER}/.well-known/oauth-protected-resource"'},
            )

        try:
            payload = jwt.decode(auth[7:], OAUTH_SECRET, algorithms=["HS256"], options={"verify_aud": False})
        except jwt.InvalidTokenError:
            return Response("Unauthorized", status_code=401)

        request.state.user_id = payload.get("sub")
        return await call_next(request)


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
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.load(resp)["data"][0]["embedding"]
        except urllib.error.HTTPError as e:
            import logging
            logging.warning("OpenAI embed error %s: %s", e.code, e.read().decode(errors="replace")[:200])
            return None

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
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.load(resp)["embeddings"]["float"][0]
        except urllib.error.HTTPError as e:
            import logging
            logging.warning("Cohere embed error %s: %s", e.code, e.read().decode(errors="replace")[:200])
            return None

    return None


def _format_memory(row: dict) -> str:
    ts = row["created_at"].strftime("%Y-%m-%d %H:%M")
    updated = ""
    if row.get("updated_at") and row["updated_at"] != row["created_at"]:
        updated = f", updated {row['updated_at'].strftime('%Y-%m-%d %H:%M')}"
    return f"## [{row['category']}] (id={row['id']}, {ts}{updated})\n{row['content']}"


def _recall_memories(query: str, limit: int = 5, user_id: str | None = None) -> str:
    """Search retavyn's memories table. Used by draft_cover_letter and draft_resume.

    No user_id filter — the memories table is single-user (personal retavyn instance)
    and resume memories were stored with user_id=NULL before DEFAULT_USER_ID was set.
    """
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
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp)["content"][0]["text"]
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise RuntimeError(f"Anthropic API error {e.code}: {body[:200]}") from e


# ---------------------------------------------------------------------------
# Job resolver
# ---------------------------------------------------------------------------

def _resolve_job(ref: str, user_id: str | None = None) -> tuple[int, str]:
    """Return (id, 'Role at Company') for a numeric id or company/role name.

    Raises ValueError with a user-facing message if the ref is ambiguous or not found.
    """
    ref = ref.strip()
    uid_clause = " AND user_id = %s" if user_id else ""

    if ref.isdigit():
        job_id = int(ref)
        with get_conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                params = (job_id, user_id) if user_id else (job_id,)
                cur.execute(
                    f"SELECT id, company, role FROM job_applications WHERE id = %s{uid_clause}",
                    params,
                )
                row = cur.fetchone()
        if not row:
            raise ValueError(f"Job id={job_id} not found.")
        return row["id"], f"{row['role']} at {row['company']}"

    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            if user_id:
                cur.execute(
                    "SELECT id, company, role FROM job_applications "
                    "WHERE (company ILIKE %s OR role ILIKE %s) AND user_id = %s "
                    "ORDER BY updated_at DESC",
                    (f"%{ref}%", f"%{ref}%", user_id),
                )
            else:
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
# Job fit analysis
# ---------------------------------------------------------------------------

def _analyze_fit(company: str, role: str, job_description: str) -> str:
    """Run a fit assessment against resume memories and return structured markdown analysis."""
    resume_text = _recall_memories(query=f"{role} {company} infrastructure DevOps cloud platform", limit=8)

    prompt = f"""You are evaluating a job opportunity for a senior DevOps/infrastructure engineer.

## Candidate Background (from resume corpus)
{resume_text}

## Job: {role} at {company}
{job_description[:3000]}

Produce a concise fit assessment in this exact markdown format:

## Fit Assessment: {role} at {company}

**Overall Fit:** [Strong / Moderate / Weak] — one sentence summary

**Stack Alignment**
- [bullet per technology match or gap]

**Seniority & Scope**
- [does the role match the candidate's level and type of work?]

**Red Flags**
- [clearance requirements, domain mismatch, unrealistic requirements, etc. — or "None"]

**Strengths for This Role**
- [specific experiences from the resume corpus that map well]

**Verdict**
One or two sentences on whether to prioritize this application."""

    return _claude_chat(prompt, max_tokens=800, model="claude-sonnet-4-6")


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
    ctx=None,
) -> str:
    """Track a new job application or opportunity.

    Args:
        company: Company name.
        role: Job title / role name.
        url: Link to the job posting.
        notes: Free-form notes about the role or company.
        job_description: Full job description text (paste from the posting — used for cover letters).
    """
    user_id = _get_user_id(ctx)
    analysis = _analyze_fit(company, role, job_description) if job_description else None
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO job_applications (company, role, url, notes, job_description, analysis, user_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (company, role, url or None, notes or None, job_description or None, analysis, user_id),
            )
            job_id = cur.fetchone()[0]
        conn.commit()
    result = f"Tracked job id={job_id}: {role} at {company} (status=researching)"
    if analysis:
        result += f"\n\n{analysis}"
    return result


@mcp.tool()
def update_job(
    job_ref: str,
    status: str = "",
    notes: str = "",
    job_description: str = "",
    salary_range: str = "",
    ctx=None,
) -> str:
    """Update a job application's status, notes, job description, or salary range.

    Valid statuses: researching, applied, screening, interview, offer, rejected, withdrawn.

    Args:
        job_ref: The job ID (e.g. "3") or a company/role name (e.g. "Acme Corp").
        status: New status (leave empty to keep current).
        notes: Updated notes (leave empty to keep current).
        job_description: Updated job description text (leave empty to keep current).
        salary_range: Salary range (e.g. "$180k-$220k") — fill in from posting or after a screen.
    """
    if not any([status, notes, job_description, salary_range]):
        return "Nothing to update — provide at least one of: status, notes, job_description."

    user_id = _get_user_id(ctx)
    try:
        job_id, _ = _resolve_job(job_ref, user_id=user_id)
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
    if salary_range:
        sets.append("salary_range = %s")
        params.append(salary_range)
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
def analyze_job(job_ref: str, ctx=None) -> str:
    """Run a fit assessment for a job application and store the result.

    Pulls the stored job description, searches resume memories for relevant experience,
    and uses Claude Sonnet to produce a structured fit assessment.

    Args:
        job_ref: The job ID (e.g. "3") or a company/role name (e.g. "dmarcian").
    """
    user_id = _get_user_id(ctx)
    try:
        job_id, _ = _resolve_job(job_ref, user_id=user_id)
    except ValueError as e:
        return str(e)
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT company, role, job_description FROM job_applications WHERE id = %s",
                (job_id,),
            )
            row = cur.fetchone()
    if not row:
        return f"Job not found."
    if not row["job_description"]:
        return f"{row['role']} at {row['company']} has no job description stored. Run update_job first."
    analysis = _analyze_fit(row["company"], row["role"], row["job_description"])
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE job_applications SET analysis = %s WHERE id = %s", (analysis, job_id))
        conn.commit()
    return analysis


@mcp.tool()
def log_interaction(
    job_ref: str,
    interaction_type: str,
    notes: str = "",
    contact_name: str = "",
    ctx=None,
) -> str:
    """Log an interaction for a job application.

    Args:
        job_ref: The job ID (e.g. "3") or a company/role name (e.g. "Acme Corp").
        interaction_type: One of: application, phone_screen, interview, follow_up, offer, rejection, contact.
        notes: What happened, what was discussed, next steps.
        contact_name: Name of the person you spoke with.
    """
    user_id = _get_user_id(ctx)
    try:
        job_id, _ = _resolve_job(job_ref, user_id=user_id)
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
def job_pipeline(status: str = "", ctx=None) -> str:
    """View the job application pipeline, optionally filtered by status.

    Args:
        status: Filter by status (researching/applied/screening/interview/offer/rejected/withdrawn).
                Leave empty to see all applications.
    """
    user_id = _get_user_id(ctx)
    uid_clause = " AND user_id = %s" if user_id else ""

    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            if status:
                params: list = [status]
                if user_id:
                    params.append(user_id)
                cur.execute(
                    f"SELECT id, company, role, status, url, notes, analysis, salary_range, location, created_at, updated_at "
                    f"FROM job_applications WHERE status = %s{uid_clause} ORDER BY updated_at DESC",
                    params,
                )
            else:
                params = [user_id] if user_id else []
                cur.execute(
                    f"SELECT id, company, role, status, url, notes, analysis, salary_range, location, created_at, updated_at "
                    f"FROM job_applications WHERE 1=1{uid_clause} ORDER BY updated_at DESC",
                    params,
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
                location_str = f" [{job['location']}]" if job["location"] else ""
                salary_str = f"\n    Salary: {job['salary_range']}" if job["salary_range"] else ""
                notes_str = f"\n    Notes: {job['notes'][:100]}" if job["notes"] else ""
                analysis_str = f"\n\n{job['analysis']}" if job["analysis"] else ""
                updated = job["updated_at"].strftime("%Y-%m-%d")
                lines.append(
                    f"**[{job['status'].upper()}] id={job['id']} — {job['role']} @ {job['company']}**{location_str}{url_str}"
                    f"\n    Updated: {updated}{last_str}{salary_str}{notes_str}{analysis_str}"
                )

    return "\n\n".join(lines)


@mcp.tool()
def get_job(job_ref: str, ctx=None) -> str:
    """Get full details for a single job application — status, URL, notes, fit analysis, and interaction history.

    Args:
        job_ref: Job ID (e.g. "12") or company/role name (e.g. "Elastic").
    """
    user_id = _get_user_id(ctx)
    try:
        job_id, _ = _resolve_job(job_ref, user_id)
    except ValueError as e:
        return str(e)

    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT id, company, role, status, url, notes, analysis, salary_range, location, created_at, updated_at "
                "FROM job_applications WHERE id = %s",
                (job_id,),
            )
            job = cur.fetchone()
            if not job:
                return f"Job id={job_id} not found."

            cur.execute(
                "SELECT interaction_type, contact_name, notes, created_at "
                "FROM job_interactions WHERE application_id = %s ORDER BY created_at ASC",
                (job_id,),
            )
            interactions = cur.fetchall()

    url_line = f"\n**URL:** {job['url']}" if job["url"] else ""
    location_line = f"\n**Location:** {job['location']}" if job["location"] else ""
    salary_line = f"\n**Salary:** {job['salary_range']}" if job["salary_range"] else "\n**Salary:** not posted"
    notes_line = f"\n**Notes:** {job['notes']}" if job["notes"] else ""
    analysis_section = f"\n\n{job['analysis']}" if job["analysis"] else ""

    header = (
        f"## {job['role']} @ {job['company']}"
        f"\n**Status:** {job['status'].upper()}  |  id={job['id']}  |  Added: {job['created_at'].strftime('%Y-%m-%d')}"
        f"{url_line}{location_line}{salary_line}{notes_line}"
    )

    if interactions:
        history_lines = ["\n\n### Interaction History"]
        for i in interactions:
            who = f" with {i['contact_name']}" if i["contact_name"] else ""
            when = i["created_at"].strftime("%Y-%m-%d")
            note = f" — {i['notes']}" if i["notes"] else ""
            history_lines.append(f"- **{i['interaction_type']}**{who} on {when}{note}")
        history = "\n".join(history_lines)
    else:
        history = ""

    return header + analysis_section + history


@mcp.tool()
def job_followup_needed(days: int = 7, ctx=None) -> str:
    """Show active applications that haven't had any interaction in N days.

    Use this as a daily check: "what needs attention today?"

    Args:
        days: Flag applications with no interaction in this many days (default 7).
    """
    user_id = _get_user_id(ctx)
    uid_clause = " AND ja.user_id = %s" if user_id else ""
    params: list = []
    if user_id:
        params.append(user_id)
    params.append(days)

    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"""
                SELECT
                    ja.id, ja.company, ja.role, ja.status, ja.updated_at,
                    max(ji.created_at) AS last_interaction
                FROM job_applications ja
                LEFT JOIN job_interactions ji ON ji.application_id = ja.id
                WHERE ja.status IN ('applied', 'screening', 'interview'){uid_clause}
                GROUP BY ja.id, ja.company, ja.role, ja.status, ja.updated_at
                HAVING max(ji.created_at) < now() - make_interval(days => %s)
                    OR max(ji.created_at) IS NULL
                ORDER BY last_interaction ASC NULLS FIRST
                """,
                params,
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
    ctx=None,
) -> str:
    """Draft a tailored cover letter using background stories from retavyn memory.

    Searches retavyn memories for stories relevant to the job requirements,
    then uses Claude Sonnet to synthesize them into a polished cover letter.

    Args:
        job_id_or_description: Either a numeric job ID or company name to pull the stored job
            description, OR paste the raw job description text directly.
        company: Company name (auto-filled if using a job_id).
        role: Job title (auto-filled if using a job_id).
    """
    user_id = _get_user_id(ctx)
    jd = ""
    ref = job_id_or_description.strip()

    if ref.isdigit() or not ref:
        try:
            job_id, _ = _resolve_job(ref, user_id=user_id) if ref else (None, None)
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
            job_id, _ = _resolve_job(ref, user_id=user_id)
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
        "led project migration production deployment team ownership",
        "security incident SMTP takeover government contracting compliance",
        "reduced improved automated cost savings reliability performance",
    ]

    story_sections: list[str] = []
    seen_ids: set[int] = set()
    for q in search_queries:
        results_text = _recall_memories(query=q, limit=5, user_id=user_id)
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
    ctx=None,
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
    user_id = _get_user_id(ctx)
    jd = ""
    ref = job_id_or_description.strip()

    if ref.isdigit() or not ref:
        try:
            job_id, _ = _resolve_job(ref, user_id=user_id) if ref else (None, None)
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
            job_id, _ = _resolve_job(ref, user_id=user_id)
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
        results_text = _recall_memories(query=q, limit=6, user_id=user_id)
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
    import uvicorn

    transport = os.environ.get("JOB_SEARCH_TRANSPORT", "stdio")

    if transport in ("sse", "streamable-http"):
        ensure_schema()
        mcp_app = mcp.streamable_http_app()

        @contextlib.asynccontextmanager
        async def lifespan(app):
            async with mcp.session_manager.run():
                yield

        app = Starlette(
            routes=[
                Route("/.well-known/oauth-authorization-server", oauth_metadata),
                Route("/.well-known/oauth-protected-resource", protected_resource_metadata),
                Route("/register", register_client, methods=["POST"]),
                Route("/authorize", authorize, methods=["GET", "POST"]),
                Route("/token", token_endpoint, methods=["POST"]),
                Mount("/", app=mcp_app),
            ],
            lifespan=lifespan,
        )
        app.add_middleware(OAuthMiddleware)
        uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("JOB_SEARCH_PORT", "8766")))
    else:
        ensure_schema()
        mcp.run()
