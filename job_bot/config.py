"""Job bot configuration — profile, scoring thresholds, company lists.

Company slugs are verified against live ATS APIs. To add a company:
- Greenhouse: check https://boards.greenhouse.io/{slug} — slug is in the URL
- Lever: check https://jobs.lever.co/{slug}
- Ashby: requires auth, not supported (API returns 401 for all public slugs)
"""

PROFILE = """
Senior DevOps / Platform / SRE Engineer, 10+ years experience.

Core stack:
- GCP: Compute Engine, Cloud Run (103+ services), GKE, Cloud SQL (20+ instances),
  Cloud Armor, Cloud Build, Cloud Monitoring, Recommender
- Terraform / OpenTofu: 268 files, 15 projects, 5 module types, 95 directories
- Kubernetes / GKE
- CI/CD: GitLab CI, GitHub Actions, Cloud Build
- Languages: Python, Bash
- Config management: Puppet Enterprise (USAA), Ansible (Honda R&D)
- Monitoring: Nagios, log-based alerting, budget alerts
- PostgreSQL, Redis
- SOC 2 Type II: 8-month certification, controls CC6.1 / CC6.3 / CC6.6

Scale / accomplishments:
- 21 GCP projects, ~$40k/month cloud spend under management
- 864,000 emails/week delivery infrastructure
- $470/month waste identified via Recommender
- $1,012–$2,847/month CUD opportunities surfaced
- SMTP takeover remediation

Targeting: Senior / Staff / Lead — DevOps, Platform Engineering, SRE, Infrastructure
Prefers: Remote-first, GCP shops
Will consider: AWS/Azure if strong remote culture; any company size or funding stage
Must have: fully remote — hybrid, in-office, or "remote with occasional travel" are disqualifying
Hard pass: defense, government, military contractors
Comp floor: see profile.txt
Location bonus: South Carolina (but not required)
"""

TITLE_KEYWORDS = [
    "devops", "dev ops", "devsecops",
    "platform engineer", "platform engineering",
    "sre", "site reliability",
    "infrastructure engineer", "infra engineer",
    "cloud engineer", "cloud ops",
    "reliability engineer",
    "ops engineer", "operations engineer",
]

AUTO_DISQUALIFY = [
    "junior", "mid-level", "associate", "entry level", "entry-level",
    "on-site only", "no remote", "in-office", "onsite only",
    "staffing", "corp-to-corp", "c2c", "body shop",
    "security clearance", "top secret", "ts/sci", "cleared",
]

PREFER_KEYWORDS = [
    "gcp", "google cloud", "terraform", "kubernetes", "gke",
    "platform engineering", "sre", "site reliability",
    "devops", "infrastructure", "iac", "finops",
    "soc 2", "remote-first", "fully remote",
]

SCORE_THRESHOLD = 7  # minimum score (1-10) to include in digest

# Greenhouse: boards-api.greenhouse.io/v1/boards/{slug}/jobs
# All slugs below verified against live API.
GREENHOUSE_COMPANIES = [
    "cloudflare",      # 447 jobs
    "datadog",         # 428 jobs
    "elastic",         # 192 jobs
    "gitlab",          # 200 jobs
    "newrelic",        # 72 jobs
    "grafanalabs",     # 151 jobs
    "fivetran",        # 173 jobs
    "pagerduty",       # 49 jobs
    "launchdarkly",    # 46 jobs
    "amplitude",       # 59 jobs
    "mixpanel",        # 51 jobs
    "cockroachlabs",   # 30 jobs
    "honeycomb",       # 10 jobs
    "planetscale",     # 6 jobs
    "dagsterlabs",     # 4 jobs
    "circleci",        # 13 jobs
    "temporal",        # (variable)
    "mongodb",         # 427 jobs
    "stripe",          # 493 jobs
    "brex",            # 227 jobs
    "twilio",          # 148 jobs
    "airtable",        # 33 jobs
    "tailscale",       # 46 jobs
    "fastly",          # 65 jobs
    "dbtlabsinc",      # 47 jobs
    "netlify",         # 2 jobs
    "coreweave",       # 249 jobs
    "vercel",          # 86 jobs
]

# Lever: api.lever.co/v0/postings/{slug}
# Slugs verified against live API. Many companies that appear on
# jobs.lever.co/{slug} have rate-limiting or use custom career sites —
# add slugs here only after confirming the API returns job data.
LEVER_COMPANIES: list[str] = [
    # Add verified slugs as you find them.
    # Check https://jobs.lever.co/{slug} first to confirm the right company,
    # then confirm the API responds at api.lever.co/v0/postings/{slug}
]

# Ashby: API requires authentication — not usable for public scraping.
# Left empty intentionally.
ASHBY_COMPANIES: list[str] = []
