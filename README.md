<h1 align="center">job-search</h1>
<p align="center"><strong>MCP Server Job application tracker and cover letter drafter for Claude.</strong></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12+-4f8ef7?style=flat-square" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/PostgreSQL-18-316192?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL 18" />
  <img src="https://img.shields.io/badge/transport-stdio%20%7C%20HTTP-22c55e?style=flat-square" alt="stdio | HTTP" />
  <img src="https://img.shields.io/badge/license-MIT-888890?style=flat-square" alt="MIT License" />
</p>

---

Track job applications, log every interaction, and draft tailored cover letters — all through Claude. Runs as a local stdio MCP server alongside Claude Code, or as a remote HTTP server accessible from claude.ai.

---

## Features

- **Application pipeline** — track companies, roles, URLs, and status through the full cycle (researching → applied → screening → interview → offer)
- **Interaction log** — record every phone screen, interview, and follow-up with notes and contact names
- **Follow-up alerts** — surface active applications that haven't had contact in N days
- **Fit analysis** — Claude Sonnet assessment of stack alignment, seniority match, and red flags; auto-runs on `track_job` when a JD is provided, stored in the pipeline alongside each application
- **Cover letter drafting** — pulls relevant background stories from [retavyn](../retavyn) memory and uses Claude Sonnet to write a tailored letter matched to the job description
- **Resume content drafting** — semantic search over your retavyn memory produces a tailored summary and prioritized bullet points for any role
- **Job bot** — daily scraper across 17 Greenhouse companies + Lever + RemoteOK + WeWorkRemotely RSS; title pre-filter, Claude Haiku scoring, two-layer dedup, auto-tracks matches into your pipeline, ntfy digest with tap-to-open Claude
- **Shared database** — lives alongside retavyn in the same PostgreSQL instance; no separate DB setup needed if retavyn is already running

---

## MCP tools

| Tool | Description |
|---|---|
| `track_job` | Add a new application — company, role, URL, notes, job description |
| `update_job` | Update status, notes, or job description by ID or company name |
| `log_interaction` | Record a phone screen, interview, follow-up, offer, or rejection |
| `job_pipeline` | View all applications, optionally filtered by status |
| `get_job` | Full details for one application — status, URL, notes, analysis, full interaction history |
| `job_followup_needed` | List active applications overdue for contact |
| `analyze_job` | Run a fit assessment on any tracked job — stack alignment, seniority, red flags, verdict |
| `draft_cover_letter` | Draft a tailored cover letter from a job ID, company name, or pasted JD |
| `draft_resume` | Draft tailored resume content prioritized for a specific role |

---

## Resume workflow

`draft_resume` doesn't produce a finished document — it produces **content to drop into your existing resume template**.

The output is two things:
1. **A tailored summary** (2-3 sentences) framing your background for the specific role
2. **A prioritized list of bullets** drawn from your retavyn memories — the most relevant experience surfaced and reordered for that JD, with real specifics (numbers, project names, technologies)

You paste that content into whatever styled template you already have. The bullets tell you what to emphasize; you decide where each one sits in your layout.

### Setting up your memory store for best results

The quality of the output depends entirely on what's in retavyn. Before using `draft_resume`, store your work history as memories in the `resume` category — one memory per role or skill area. This gives the semantic search a rich, specific pool to draw from rather than a flat document.

A good starting point is your ATS resume (the keyword-dense version optimized for applicant tracking systems — Claude can help you create one if you don't have it). Break it into per-role memories so each piece is independently retrievable:

```
remember(
  content="Sightly | Lead DevOps Engineer | March 2023–Present\n- Led SOC 2 Type II...",
  category="resume",
  tags=["resume", "sightly", "security"]
)
```

The more specific the memories (real numbers, named projects, concrete outcomes), the more specific the output.

---

## Quickstart

A realistic walkthrough of the full job search flow. These are plain Claude conversations — no commands to run, no syntax to remember.

Each step shows:
- **You say** — what you type to Claude
- **Claude calls** — the tool Claude executes behind the scenes

---

### Step 1 — Find a role, add it to the tracker

You spot a job posting. Track it while you decide whether to apply.

**You say:**
> Track this role for me: Senior Platform Engineer at Acme Corp. URL is https://careers.acmecorp.example/jobs/123. Notes: strong Kubernetes focus, series B, seems well-funded.

**Claude calls:**
```
track_job(
  company="Acme Corp",
  role="Senior Platform Engineer",
  url="https://careers.acmecorp.example/jobs/123",
  notes="strong Kubernetes focus, series B, seems well-funded"
)
→ Tracked job id=3: Senior Platform Engineer at Acme Corp (status=researching)
```

---

### Step 2 — Add the job description for cover letter use

Paste the full job description so `draft_cover_letter` can use it later. The URL is just a bookmark — Claude doesn't fetch it.

**You say:**
> Add the job description to Acme Corp: [paste full JD text here]

**Claude calls:**
```
update_job(
  job_ref="Acme Corp",
  job_description="We're looking for a senior platform engineer to own our Kubernetes infrastructure..."
)
→ Updated job id=3: Senior Platform Engineer at Acme Corp → status=researching
```

---

### Step 3 — Draft a cover letter before applying

Before you hit submit, generate a tailored letter grounded in your retavyn memory.

**You say:**
> Draft a cover letter for the Acme Corp role.

**Claude calls:**
```
draft_cover_letter(job_id_or_description="Acme Corp")
→ [letter + "## Stories Used" section listing which memories were drawn from]
```

The tool runs four semantic searches against your retavyn memories, selects the most relevant stories, and sends them to Claude Sonnet to write the letter. You'll see a `## Stories Used` section at the end so you know exactly what it pulled.

---

### Step 4 — Mark it applied, log the submission

Once you've sent the application:

**You say:**
> I applied to the Acme Corp role today. Referral from Jane Smith.

**Claude calls:**
```
update_job(job_ref="Acme Corp", status="applied")
log_interaction(
  job_ref="Acme Corp",
  interaction_type="application",
  notes="Submitted via their careers portal. Referral from Jane Smith."
)
```

---

### Step 5 — Log a phone screen

A recruiter calls. Log it while it's fresh.

**You say:**
> Log a phone screen for Acme Corp with Sarah from their HR team. We talked about the team structure and comp range ($180-220k). They want to move to a technical screen next week.

**Claude calls:**
```
log_interaction(
  job_ref="Acme Corp",
  interaction_type="phone_screen",
  contact_name="Sarah (Acme HR)",
  notes="Team structure, comp range $180-220k. Technical screen next week."
)
update_job(job_ref="Acme Corp", status="screening")
```

---

### Step 6 — Log interviews as they happen

Each interview round gets its own entry.

**You say:**
> Had a technical interview at Acme Corp today with the platform team lead, Marcus. We did a deep Kubernetes troubleshooting session and a Terraform architecture discussion. Felt good. They mentioned a take-home exercise coming.

**Claude calls:**
```
log_interaction(
  job_ref="Acme Corp",
  interaction_type="interview",
  contact_name="Marcus (platform team lead)",
  notes="K8s troubleshooting, Terraform architecture. Take-home exercise coming."
)
update_job(job_ref="Acme Corp", status="interview")
```

---

### Step 7 — Check what needs a follow-up

Use this as a daily or weekly prompt to stay on top of active applications.

**You say:**
> What applications need follow-up?

**Claude calls:**
```
job_followup_needed(days=7)
→ Lists any applied/screening/interview roles with no interaction in the last 7 days
```

Adjust `days` to tighten or loosen the threshold — `days=3` during active interview cycles, `days=14` when things are slower.

---

### Step 8 — Review your full pipeline

**You say:**
> Show me my full pipeline.

**Claude calls:**
```
job_pipeline()
→ All applications, most recently updated first, with last interaction summary
```

Filter by stage:

**You say:**
> Show me everything in the interview stage.

**Claude calls:**
```
job_pipeline(status="interview")
```

---

### Step 9 — Close it out (offer or rejection)

**If you get an offer:**

**You say:**
> Got an offer from Acme Corp! $195k base plus equity. Deadline is May 10th.

**Claude calls:**
```
log_interaction(
  job_ref="Acme Corp",
  interaction_type="offer",
  notes="$195k base + equity. Deadline to respond: 2026-05-10."
)
update_job(job_ref="Acme Corp", status="offer")
```

**If it doesn't work out:**

**You say:**
> Acme Corp came back as a rejection. They said they went with someone with more GCP-specific experience.

**Claude calls:**
```
log_interaction(
  job_ref="Acme Corp",
  interaction_type="rejection",
  notes="Went with a candidate with more GCP-specific experience."
)
update_job(job_ref="Acme Corp", status="rejected")
```

---

### Full status lifecycle

```
researching → applied → screening → interview → offer
                                              ↘ rejected
                                              ↘ withdrawn
```

---

## Job bot

The job bot runs daily, finds new postings across configured sources, scores them against your profile, and drops the matches directly into your pipeline — before you've opened Claude.

```
scrape (1,997 jobs)
  → title filter (~55 candidates)
    → Claude Haiku scoring
      → threshold filter (score ≥ 7/10)
        → URL dedup (file cache + DB check)
          → track_job + ntfy digest
```

**Sources:**
- **Greenhouse** — 17 companies configured (`cloudflare`, `datadog`, `elastic`, `gitlab`, `grafanalabs`, and others); fetches full job content via `boards-api.greenhouse.io`
- **Lever** — configured via `LEVER_COMPANIES` in `config.py`; slugs must be verified against the live API before adding
- **RemoteOK** — filtered to DevOps/SRE/infrastructure/platform/cloud/kubernetes/terraform tags
- **WeWorkRemotely** — DevOps & SysAdmin RSS feed

**How scoring works:**

A title pre-filter eliminates ~96% of postings before any API call — only roles with titles matching `devops`, `sre`, `platform engineer`, `site reliability`, `infrastructure engineer`, and related terms are scored. This keeps API costs low and run time under two minutes.

Surviving jobs are scored 1–10 by Claude Haiku against a profile in `job_bot/config.py`. Jobs at or above `SCORE_THRESHOLD` (default: 7) are checked against two dedup layers — the `.seen_urls.json` file (prevents re-scoring across runs) and the `job_applications` table (prevents re-tracking already-known roles). New matches are inserted with the Haiku scoring output stored as the `analysis` field, so `job_pipeline` shows the assessment immediately.

**Delivery:**

An ntfy notification is sent after each run. The `Click` header points to `https://claude.ai` — tapping the notification on mobile opens Claude directly. From there, `job_pipeline()` shows the new matches with scores and assessments already populated.

**Running locally:**

```bash
set -a && source .env && set +a
python -m job_bot.run          # full run
python -m job_bot.run --limit 5  # cap API calls for testing
```

**On the VM:**

`setup.sh` installs a systemd timer that fires daily at 08:00 UTC. `Persistent=true` ensures a run is caught up if the VM was offline.

```bash
# Manual trigger
sudo systemctl start job-bot

# Watch live
sudo journalctl -u job-bot -f

# Add companies
# Edit job_bot/config.py → GREENHOUSE_COMPANIES or LEVER_COMPANIES, then redeploy
```

**Required env vars for the bot:**

| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Claude Haiku scoring |
| `NTFY_TOPIC` | ntfy.sh topic for digest delivery |

---

## How it works

Each job application lives in `job_applications`. Interactions (calls, interviews, emails) are logged in `job_interactions` as a timeline attached to each application.

`draft_cover_letter` runs four semantic searches against the retavyn `memories` table to find relevant background stories, then feeds those stories plus the job description to Claude Sonnet to write the letter. If retavyn hasn't been set up yet, the other tools still work fine — only cover letter and resume drafting degrade gracefully.

---

## Design decisions

This project is intentionally structured to illustrate MCP server patterns rather than to find the most efficient solution to every problem. Several choices were made for educational clarity, and a few of them carry a cost worth understanding.

---

### Separate project, not a retavyn extension

The simplest path would have been to add these tools directly to retavyn — they share the same PostgreSQL instance, the same OAuth infrastructure, and now the same database users. Instead, job-search lives as a standalone repo with its own venv, its own deploy, and its own documentation.

The reason is illustrative value: a second complete MCP server that can stand independently is more useful as a reference than a set of extra functions tucked into an existing one. If you're building your own MCP server, you learn more from two working examples than from one.

---

### Duplicated OAuth code

The OAuth 2.0 + PKCE implementation in `main.py` is copied verbatim from retavyn rather than extracted into a shared library. In a production system you'd factor this into a package and import it in both places. Here it's left as-is to keep each project self-contained and independently readable — you can understand the full auth flow by reading one file.

---

### Direct database access instead of MCP cross-talk

`draft_cover_letter` and `draft_resume` need retavyn's memories. The MCP-native approach would be for job-search to call retavyn's `recall` tool over the network as a client. Instead, both servers connect to the same PostgreSQL instance and job-search runs SQL queries against the `memories` table directly.

This is simpler and faster for a co-located deployment, but it creates an implicit schema dependency — job-search has to know retavyn's table structure. If retavyn changes its schema, job-search breaks silently. For a personal single-user tool running on shared infrastructure this is an acceptable tradeoff. For a multi-tenant production system it would not be.

---

### Shared users table

Rather than managing its own user credentials, job-search reads from retavyn's `users` table. The same `rtv_` token authenticates to both servers. This is convenient — one credential, two servers — but it means job-search can't be deployed independently without retavyn having set up the `users` table first. The `_lookup_user_by_token` function catches the `UndefinedTable` error and falls back to the legacy `OAUTH_PASSWORD` mode, so it degrades gracefully rather than crashing.

---

### Conversational interface, no web UI

A Kanban board or pipeline view would look polished. But the entire interaction model is conversational — you tell Claude what happened, Claude calls the tools. A frontend would duplicate that interface for a dataset that might have 20 jobs at most. `job_pipeline()` gets you the same information in one call. This tradeoff would look different if the pipeline were larger or needed to be shared with someone who isn't using Claude.

---

### Job bot runs on the VM, not in CI

The job bot was initially wired to a GitLab CI scheduled pipeline. CI runners are the natural home for scheduled jobs — but this one connects to PostgreSQL to insert tracked applications, and the database only listens on localhost. Exposing the DB port over the public internet to satisfy a CI runner adds attack surface for a job that needs nothing from the CI environment except Python and network access.

The VM already has everything: the repo, the venv, the `.env`, and direct DB access. A systemd timer with `Persistent=true` gives the same scheduling semantics as CI with no networking tradeoffs and cleaner logs via `journalctl`.

---

### Inline schema, no init.sql

retavyn has an `init.sql` because its schema requires PostgreSQL extensions (pgvector), triggers, and GIN indexes that can't be created idempotently inline. job-search tables are plain — no extensions, no triggers, no special indexes — so `ensure_schema()` handles creation at startup with `CREATE TABLE IF NOT EXISTS`. Less infrastructure, less to explain.

---

## Integration with retavyn

job-search is a companion to **[retavyn](https://github.com/mbucknam/retavyn)**, a persistent memory MCP server for Claude. The two projects share a PostgreSQL database but run as separate MCP servers — Claude calls both independently and routes based on what you're asking.

### What retavyn provides

retavyn stores long-term memories across Claude sessions — career history, project stories, technical decisions, anything worth remembering. job-search reads from that memory store to power `draft_cover_letter` and `draft_resume`.

When you call either drafting tool, it runs semantic searches against retavyn's `memories` table to find the most relevant background stories for the role — past projects, measurable wins, specific technical experience. Those stories are fed to Claude Sonnet alongside the job description to produce output grounded in real specifics rather than generic claims.

### The dependency is one-way

```
job-search  ──reads──►  memories table  (owned by retavyn)
retavyn     ──knows nothing about──►  job-search
```

retavyn doesn't need to be running for job-search to start. Five of the seven tools work with no retavyn involvement at all. Only `draft_cover_letter` and `draft_resume` require the `memories` table — and if it's missing, those tools return a clear error rather than crashing.

### Running both servers together

**Local (Claude Code, stdio):**

Add both to `~/.mcp.json`:

```json
{
  "mcpServers": {
    "retavyn": {
      "type": "stdio",
      "command": "/path/to/retavyn/venv/bin/python",
      "args": ["/path/to/retavyn/main.py"]
    },
    "job-search": {
      "type": "stdio",
      "command": "/path/to/job-search/venv/bin/python",
      "args": ["/path/to/job-search/main.py"]
    }
  }
}
```

**Remote (claude.ai, HTTP):**

Both servers can be deployed on the same VM and exposed via separate Cloudflare tunnel routes. Add both to claude.ai's MCP settings:

```
retavyn:    https://mcp.retavyn.com/mcp
job-search: https://mcp-jobs.retavyn.com/mcp
```

Both use the same `rtv_` token for authentication — authenticating to one is authenticating to both.

---

## Setup

### Local (stdio)

```bash
git clone <this repo>
cd job-search

# Symlink retavyn's .env if using a shared DB (recommended)
ln -sf ../retavyn/.env .env
# Or copy and fill in your own:
cp .env.example .env

./setup.sh
```

Add to `~/.mcp.json` and restart Claude Code. The tools appear automatically.

### Remote (HTTP, for claude.ai)

On the GCE VM:

```bash
# Add to .env:
JOB_SEARCH_TRANSPORT=streamable-http
JOB_SEARCH_PORT=8766
JOB_SEARCH_ISSUER=https://mcp-jobs.retavyn.com
DEFAULT_USER_ID=<your-user-id>

./setup.sh   # installs systemd service and starts the server
```

Then add a Cloudflare tunnel route (`mcp-jobs.retavyn.com → http://localhost:8766`) and register `https://mcp-jobs.retavyn.com/mcp` in claude.ai's MCP settings.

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
| `ANTHROPIC_API_KEY` | — | Required for `draft_cover_letter`, `draft_resume`, and job bot scoring |
| `NTFY_TOPIC` | — | ntfy.sh topic for job bot digest notifications |
| `JOB_SEARCH_TRANSPORT` | `stdio` | `streamable-http` to enable HTTP server mode |
| `JOB_SEARCH_PORT` | `8766` | Port for HTTP mode |
| `JOB_SEARCH_ISSUER` | `https://mcp-jobs.retavyn.com` | OAuth issuer URL |
| `OAUTH_SECRET` | — | JWT signing secret (required for HTTP mode; shared with retavyn) |
| `OAUTH_PASSWORD` | — | Legacy fallback password (ignored if retavyn users table has rows) |
| `DEFAULT_USER_ID` | — | User ID for stdio/CLI mode (maps to a retavyn user) |

---

© 2026 Matt Bucknam — [MIT License](LICENSE)
