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
draft_cover_letter(job_id_or_description="3")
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
