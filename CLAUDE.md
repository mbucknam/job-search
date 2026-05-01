# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Job search tracker MCP server. Tracks applications, logs interactions, and drafts cover letters by pulling background stories from a retavyn memory store.

Runs as a local stdio MCP server (Claude Code) or as a remote HTTP server on the same VM as retavyn (claude.ai). Both transports are live.

## Stack

- Python + FastMCP SDK
- PostgreSQL (shared with retavyn — same host/DB, separate tables)
- Starlette + Uvicorn (HTTP mode), OAuth 2.0 + PKCE (shared with retavyn)
- `.env` is a symlink to `../retavyn/.env`

## Running

```bash
./setup.sh              # first-time setup (venv + install deps)
python main.py          # stdio mode (used by Claude Code via ~/.mcp.json)
```

HTTP mode is deployed on the GCE VM at `https://mcp-jobs.retavyn.com/mcp`. See SERVER.md for deployment details.

## MCP Tools

| Tool | Description |
|---|---|
| `track_job` | Add a new job application |
| `update_job` | Update status, notes, or job description |
| `log_interaction` | Log a phone screen, interview, follow-up, etc. |
| `job_pipeline` | View all applications, optionally filtered by status |
| `get_job` | Get full details for a single job — status, URL, notes, analysis, interaction history |
| `job_followup_needed` | Show active applications overdue for contact |
| `draft_cover_letter` | Draft a tailored cover letter using retavyn memories |
| `draft_resume` | Draft tailored resume content prioritized for a specific role |

## DB Schema

Two tables in the shared retavyn postgres instance:

- `job_applications` — company, role, url, status, notes, job_description
- `job_interactions` — application_id (FK), interaction_type, contact_name, notes

`ensure_schema()` creates both tables on startup via `CREATE TABLE IF NOT EXISTS`. There is no separate `init.sql` file — the tables are plain (no triggers, no extensions, no special indexes) so the inline schema is sufficient. retavyn has `init.sql` because its `memories` table requires tsvector triggers, a GIN index, and the pgvector extension.

## Environment Variables

Inherited from retavyn's `.env` via symlink:

| Variable | Purpose |
|---|---|
| `MEMORY_DB_HOST/PORT/NAME/USER/PASSWORD` | Postgres connection |
| `EMBEDDING_PROVIDER` | `openai` or `cohere` — used by `draft_cover_letter` recall |
| `OPENAI_API_KEY` | Required if `EMBEDDING_PROVIDER=openai` |
| `COHERE_API_KEY` | Required if `EMBEDDING_PROVIDER=cohere` |
| `ANTHROPIC_API_KEY` | Required for `draft_cover_letter` (calls Claude Sonnet) |
| `JOB_SEARCH_TRANSPORT` | `streamable-http` to enable HTTP mode (default: `stdio`) |
| `JOB_SEARCH_PORT` | Port for HTTP mode (default: `8766`) |
| `JOB_SEARCH_ISSUER` | OAuth issuer URL (default: `https://mcp-jobs.retavyn.com`) |
| `OAUTH_SECRET` | JWT signing secret — shared with retavyn (required for HTTP mode) |
| `DEFAULT_USER_ID` | User ID for stdio/CLI mode |

## Notes

- `draft_cover_letter` reads from the retavyn `memories` table for background stories. If retavyn has never been set up, that tool degrades gracefully — all other tools work fine.
- The dependency is one-way: job-search reads from `memories`, retavyn is unaware of job-search.
