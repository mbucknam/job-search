# TODO

## Vision

job-search gives Claude a persistent job application tracker with AI-assisted resume and cover letter drafting. It connects to retavyn's memory corpus to pull real career stories and tailor application materials to specific roles — so every application starts from actual experience, not a generic template.

Runs as both a local stdio MCP server (Claude Code) and a remote HTTP server (claude.ai), sharing retavyn's PostgreSQL instance and Cloudflare tunnel.

## Tasks

### Done
- [x] Core tracking — `track_job`, `update_job`, `log_interaction`, `job_pipeline`, `job_followup_needed`
- [x] Cover letter drafting — `draft_cover_letter` pulls resume stories from retavyn memories via semantic search
- [x] Resume content drafting — `draft_resume` produces tailored summary + prioritized bullets from memory corpus
- [x] HTTP transport — deployed at `https://mcp-jobs.retavyn.com/mcp` via shared Cloudflare tunnel
- [x] OAuth authentication — shared OAuth infrastructure with retavyn (same DB, same OAUTH_SECRET)
- [x] Multi-user support — per-user token auth via shared `users` table
- [x] job_ref resolution — accept company name or numeric ID in `update_job` and `log_interaction`
- [x] Fit analysis — `analyze_job` runs Claude Sonnet fit assessment (stack, seniority, red flags, verdict); auto-runs on `track_job` when JD is provided; stored in `analysis` column
- [x] Analysis in pipeline — `job_pipeline` now shows fit assessment alongside each application
- [x] personal/ directory — gitignored local dir for resume/cover letter drafts and review notes
- [x] Document review — cross-reference generated drafts against memory corpus for hallucinations and factual errors

### Pending

#### Company Intelligence
- [ ] Web research pass in `analyze_job` — scrape Glassdoor rating, Layoffs.fyi history, funding stage, LinkedIn headcount trend, recent news before fit assessment
- [ ] Fold company intel into verdict — "strong stack match, but 3 layoffs in 18 months and 2.8 Glassdoor" is more actionable than stack alignment alone
- [ ] Company health score — structured field alongside fit score

#### Document Quality
- [ ] Hallucination check tool — cross-reference draft output against memory corpus automatically, flag unverified claims
- [ ] Version history for drafts — track which draft was sent, diff against revised versions
- [ ] docx export — generate formatted Word document from markdown draft

#### Scoring & Discovery
- [ ] Company follow-through — after scoring, if a company has a high-scoring job with a location red flag, surface all other title-filtered jobs from that company even if they scored below threshold. "You almost matched here, here are their other openings." Post-scoring pass, no new scraping needed.

#### Job Ingestion
- [x] Job Bot — `job_bot/` module: daily scraper for Greenhouse + Lever + RemoteOK + WeWorkRemotely, scores via Claude Haiku, auto-tracks matches into pipeline, delivers ntfy digest with tap-to-open CA; runs as systemd timer on GCE VM
  - Greenhouse: `boards-api.greenhouse.io/v1/boards/{slug}/jobs` — 17 verified companies in config
  - Lever: `api.lever.co/v0/postings/{slug}` — needs slug verification (Ashby requires auth, excluded)
  - RSS: RemoteOK + WeWorkRemotely DevOps/SRE feed
  - Title pre-filter reduces ~2000 jobs to ~55 before hitting Claude API
  - Dedup via `.seen_urls.json` on VM + URL check in DB (tracker.py)
  - systemd timer fires daily at 08:00 UTC; `Persistent=true` catches missed runs
- [ ] Expand Greenhouse company list — find a curated GitHub list of remote-first tech companies on Greenhouse, filter to SRE/Platform-hiring profiles, add verified slugs to config

#### Company List Seeding (discovery pipeline)
- [x] ATS auto-discovery — `job_bot/discover.py` + `discover_companies.py`: given (company, domain), scrapes career page HTML for ATS embed URLs, falls back to slug-guess + API verification. Outputs formatted config.py additions.
- [x] Ashby support — `posting-public/jobPostings/{slug}` is unauthenticated; 19 slugs verified and added to `ASHBY_COMPANIES`
- [x] First seed run — 52 companies probed, 28 discovered (8 Greenhouse, 1 Lever, 19 Ashby); results in `personal/discovery_results.txt`
- [x] CNCF landscape — parse `landscape.yml` from cncf/landscape, filter to infra/DevOps categories, skip foundation-owned projects, feed into discover_companies.py
- [ ] VC portfolio pages — Battery Ventures, a16z, Redpoint, Lightspeed, Bessemer, Emergence Capital; scrape portfolio pages for company name + domain
- [ ] Y Combinator directory — `ycombinator.com/companies`, filter by B2B SaaS / developer tools / infrastructure
- [ ] Greenhouse index — scrape `boards.greenhouse.io` company listing for companies actively posting jobs right now
- [ ] Lever index — scrape `jobs.lever.co` company listing similarly
- [ ] ATS auto-fetch in `track_job` — given a job posting URL, auto-pull the JD so you don't have to paste it manually
  - Greenhouse: `boards-api.greenhouse.io/v1/boards/{company}/jobs/{job_id}` — parse slug + id from URL
  - Lever: `api.lever.co/v0/postings/{company}/{job_id}`
  - Ashby: requires auth (API returns 401) — skip or find workaround

#### Pipeline & Workflow
- [ ] `job_pipeline` stage view — Kanban-style grouping by status instead of flat list
- [ ] Interview prep tool — given a job, pull relevant stories from memory corpus and format as STAR answers
- [ ] Salary tracking — add compensation field, track offer details separately from notes
- [ ] Follow-up email drafting — draft check-in emails based on interaction history

#### Infrastructure
- [ ] CI/CD — GitLab CI pipeline for auto-deploy on push (git pull + systemctl restart via SSH)
- [ ] Backfill user_id on track_job — new jobs created via stdio should inherit DEFAULT_USER_ID so CA can see them immediately
