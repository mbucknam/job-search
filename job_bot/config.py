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
    # --- DevOps / CI-CD / observability tooling ---
    "cloudflare",      # CDN / network infra
    "datadog",         # observability
    "elastic",         # search / observability
    "grafanalabs",     # observability
    "newrelic",        # observability
    "honeycomb",       # observability
    "sumologic",       # cloud SIEM / observability
    "cribl",           # observability pipeline / log routing
    "axiom",           # log analytics
    "pagerduty",       # incident management
    "circleci",        # CI/CD
    "buildkite",       # CI/CD
    "jfrog",           # artifact registry / DevOps toolchain
    "launchdarkly",    # feature flags
    "temporal",        # workflow orchestration
    "dagsterlabs",     # data orchestration
    "dbtlabsinc",      # data transformation

    # --- Cloud infra / Kubernetes / security ---
    "tailscale",       # zero-trust networking
    "chainguard",      # supply chain security / k8s
    "upbound",         # Crossplane / k8s infra
    "coreweave",       # GPU cloud
    "fastly",          # edge cloud

    # --- Databases / data platform ---
    "cockroachlabs",   # distributed SQL
    "mongodb",         # document database
    "planetscale",     # serverless MySQL
    "databricks",      # data / AI platform
    "clickhouse",      # OLAP database
    "starburst",       # distributed SQL / Trino
    "redpandadata",    # Kafka-compatible streaming

    # --- Developer tools / SaaS platforms ---
    "gitlab",          # DevSecOps platform
    "fivetran",        # data integration
    "postman",         # API platform
    "figma",           # design platform (strong SRE org)
    "mattermost",      # self-hosted collaboration
    "netlify",         # web platform
    "vercel",          # web platform
    "airtable",        # low-code platform

    # --- Large tech with strong SRE orgs ---
    "airbnb",          # marketplace
    "lyft",            # rideshare
    "reddit",          # social platform
    "discord",         # communications
    "dropbox",         # cloud storage
    "coinbase",        # crypto exchange
    "robinhood",       # fintech / trading
    "instacart",       # grocery delivery
    "samsara",         # IoT fleet management
    "duolingo",        # edtech

    # --- Identity / security ---
    "okta",            # identity platform
    "orca",            # cloud security

    # --- Fintech ---
    "stripe",          # payments
    "brex",            # corporate cards
    "twilio",          # communications API
    "amplitude",       # product analytics
    "mixpanel",        # product analytics
    "chime",           # neobank
    "marqeta",         # card issuing platform

    # --- AI / ML infra ---
    "anthropic",       # AI lab
    "scaleai",         # AI data platform
]

# Lever: api.lever.co/v0/postings/{slug}
# Slugs verified against live API. Many companies that appear on
# jobs.lever.co/{slug} have rate-limiting or use custom career sites —
# add slugs here only after confirming the API returns job data.
LEVER_COMPANIES: list[str] = [
    "plaid",      # fintech infrastructure
    "metabase",   # open-source BI
    "neon",       # serverless Postgres
]

# Ashby: API requires authentication — not usable for public scraping.
# Left empty intentionally.
ASHBY_COMPANIES: list[str] = []
