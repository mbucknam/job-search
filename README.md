<h1 align="center">job-search</h1>
<p align="center"><strong>Job application tracker and cover letter drafter for Claude.</strong></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12+-4f8ef7?style=flat-square" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/PostgreSQL-18-316192?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL 18" />
  <img src="https://img.shields.io/badge/transport-stdio-22c55e?style=flat-square" alt="stdio" />
  <img src="https://img.shields.io/badge/license-MIT-888890?style=flat-square" alt="MIT License" />
</p>

---

Track job applications, log every interaction, and draft tailored cover letters — all through Claude. Runs as a local MCP server alongside Claude Code.

---

## Features

- **Application pipeline** — track companies, roles, URLs, and status through the full cycle (researching → applied → screening → interview → offer)
- **Interaction log** — record every phone screen, interview, and follow-up with notes and contact names
- **Follow-up alerts** — surface active applications that haven't had contact in N days
- **Cover letter drafting** — pulls relevant background stories from [retavyn](../retavyn) memory and uses Claude Sonnet to write a tailored letter matched to the job description
- **Shared database** — lives alongside retavyn in the same PostgreSQL instance; no separate DB setup needed if retavyn is already running

---

## MCP tools

| Tool | Description |
|---|---|
| `track_job` | Add a new application — company, role, URL, notes, job description |
| `update_job` | Update status, notes, or job description by ID |
| `log_interaction` | Record a phone screen, interview, follow-up, offer, or rejection |
| `job_pipeline` | View all applications, optionally filtered by status |
| `job_followup_needed` | List active applications overdue for contact |
| `draft_cover_letter` | Draft a tailored cover letter from a job ID or pasted description |

---

## How it works

Each job application lives in `job_applications`. Interactions (calls, interviews, emails) are logged in `job_interactions` as a timeline attached to each application.

`draft_cover_letter` runs four semantic searches against the retavyn `memories` table to find relevant background stories, then feeds those stories plus the job description to Claude Sonnet to write the letter. If retavyn hasn't been set up yet, the other five tools still work fine — only cover letter drafting degrades gracefully.

---

## Integration with retavyn

job-search is a companion to **[retavyn](https://github.com/mbucknam/retavyn)**, a persistent memory MCP server for Claude. The two projects share a PostgreSQL database but run as separate MCP servers.

### What retavyn provides

retavyn stores long-term memories across Claude sessions — career history, project stories, technical decisions, anything worth remembering. job-search reads from that memory store to power `draft_cover_letter`.

When you call `draft_cover_letter`, it runs semantic searches against retavyn's `memories` table to find the most relevant background stories for the role — past projects, measurable wins, specific technical experience. Those stories are fed to Claude Sonnet alongside the job description, which uses them to write a letter grounded in real specifics rather than generic claims.

### The dependency is one-way

```
job-search  ──reads──►  memories table  (owned by retavyn)
retavyn     ──knows nothing about──►  job-search
```

retavyn doesn't need to be running for job-search to start. Five of the six tools (`track_job`, `update_job`, `log_interaction`, `job_pipeline`, `job_followup_needed`) work with no retavyn involvement at all. Only `draft_cover_letter` requires the `memories` table — and if it's missing, that tool returns a clear error rather than crashing.

### What you need in retavyn for cover letters to work

The quality of the cover letter depends entirely on what's in your retavyn memory. Before using `draft_cover_letter`, make sure you've stored memories covering:

- Specific projects you've led or contributed to, with outcomes
- Measurable wins (cost savings, reliability improvements, migration success)
- Technical domains you want to highlight (Kubernetes, Terraform, cloud platforms, etc.)
- Any unusual or memorable stories from your work history

The more specific and story-like the memories, the better the letters. Generic summaries produce generic letters.

### Running both servers together

Add both to `~/.mcp.json`:

```json
{
  "mcpServers": {
    "retavyn": {
      "type": "http",
      "url": "https://mcp.retavyn.com/mcp"
    },
    "job-search": {
      "type": "stdio",
      "command": "/path/to/job-search/venv/bin/python",
      "args": ["/path/to/job-search/main.py"]
    }
  }
}
```

They connect to the same PostgreSQL instance but operate independently. retavyn can be local stdio or a remote HTTP server — job-search queries the DB directly either way.

---

## Setup

```bash
git clone <this repo>
cd job-search

# Copy and fill in credentials
cp .env.example .env

# Create venv and install deps
./setup.sh
```

Add to `~/.mcp.json` (see the [retavyn integration](#integration-with-retavyn) section for the combined config):

```json
"job-search": {
  "type": "stdio",
  "command": "/path/to/job-search/venv/bin/python",
  "args": ["/path/to/job-search/main.py"]
}
```

Restart Claude Code. The six tools will appear automatically.

---

## Sharing a database with retavyn

If retavyn is already running, point `.env` at the same PostgreSQL instance and skip the DB setup — `job_applications` and `job_interactions` are created automatically on first startup via `CREATE TABLE IF NOT EXISTS`.

The easiest approach if retavyn is a sibling directory:

```bash
ln -sf ../retavyn/.env .env
```

---

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `MEMORY_DB_HOST` | `localhost` | PostgreSQL host |
| `MEMORY_DB_PORT` | `5433` | PostgreSQL port |
| `MEMORY_DB_NAME` | `retavyn` | Database name |
| `MEMORY_DB_USER` | `claude` | Database user |
| `MEMORY_DB_PASSWORD` | — | Database password |
| `EMBEDDING_PROVIDER` | — | `openai` or `cohere` — enables semantic recall in cover letters |
| `OPENAI_API_KEY` | — | Required if `EMBEDDING_PROVIDER=openai` |
| `COHERE_API_KEY` | — | Required if `EMBEDDING_PROVIDER=cohere` |
| `ANTHROPIC_API_KEY` | — | Required for `draft_cover_letter` |

---

© 2026 Matt Bucknam — [MIT License](LICENSE)
