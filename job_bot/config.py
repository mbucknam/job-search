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
Prefers: Remote-first; AWS/Azure/multi-cloud environments are a mild positive (career diversification opportunity)
GCP note: GCP is the candidate's primary strength and differentiator — score it as a skill asset, NOT as a company preference. A non-GCP shop is neutral or positive, never a flag.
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
    "cloud infrastructure", "cloud platform",
    "reliability engineer",
    "ops engineer", "operations engineer",
    "staff engineer",
    "principal engineer",
    "systems engineer",
    "kubernetes engineer",
    "terraform",
    "architect",
    "mlops",
    "gitops",
]

TITLE_EXCLUDE_KEYWORDS = [
    "sales", "director", "marketing", "finance", "accounting",
    "recruiter", "hr ", "human resources", "legal", "counsel",
    "designer", "product manager", "program manager",
    "data scientist", "analyst", "account executive",
    "customer success", "support engineer",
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

# Workday: each entry needs tenant, subdomain (wd1/wd5/etc.), instance, category_id, name.
# category_id: from POST /wday/cxs/{tenant}/{instance}/jobs {"limit":1,"appliedFacets":{}}
# → look in facets[jobFamilyGroup].values[].id for the relevant category.
WORKDAY_COMPANIES = [
    {
        "tenant": "cvshealth",
        "subdomain": "wd1",
        "instance": "CVS_Health_Careers",
        "category_id": "e65dbadf6a50100168ed86fe4cf50001",  # Technology (179 jobs)
        "company_name": "CVS Health",
    },
]

SCORE_THRESHOLD = 7  # minimum score (1-10) to include in digest
SCORE_LIMIT = 100    # max jobs scored per run — prevents cold-cache spikes after company list expansions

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

    # --- Discovered via discover_companies.py ---
    "sourcegraph91",   # Sourcegraph — dev tools
    "kentik",          # network observability
    "togetherai",      # AI infra / inference
    "soloioinc",       # Solo.io — service mesh / Envoy
    "materialize",     # streaming SQL / real-time data
    "imply",           # Imply — Druid / real-time analytics
    "cortex",          # internal developer portal
    "gusto",           # HR / payroll platform

    # --- Discovered via discover_cncf.py ---
    "apollo",          # Apollo — GraphQL platform
    "blackduck",       # Black Duck — software supply chain security
    "fossainc",        # FOSSA — open source license compliance
    "nirmata",         # Nirmata — Kubernetes policy management
    "tenableinc",      # Tenable — cloud security (Terrascan)
    "tigera",          # Tigera — Calico / network security
    "commvault",       # Commvault — data protection
    "purestorage",     # Pure Storage — cloud storage
    "aviatrix",        # Aviatrix — cloud networking
    "katalyst",        # Katalyst — resource management
    "ngrokinc",        # ngrok — ingress / tunneling
    "edb",             # EDB — Enterprise PostgreSQL
    "intersystems",    # InterSystems — data platform
    "neo4j",           # Neo4j — graph database
    "singlestore",     # SingleStore — real-time SQL
    "yugabyte",        # YugabyteDB — distributed SQL
    "beam",            # Beam — infrastructure platform
    "gradle",          # Gradle / Develocity — build tooling
    "akuity",          # Akuity — Argo CD platform
    "harnessinc",      # Harness — CI/CD platform
    "liquibase",       # Liquibase — database change management
    "jetbrains",       # JetBrains — developer tools
    "accordion",       # Accordion — financial ops
    "canonical",       # Canonical — Ubuntu / Charmed K8s
    "controlplane",    # Control Plane — managed Kubernetes
    "toast",           # Toast — restaurant tech platform
    "platformsh",      # Platform.sh — PaaS
    "encore",          # Encore — backend framework
    "pubnub",          # PubNub — realtime messaging
    "gremlin",         # Gremlin — chaos engineering
    "catchpoint",      # Catchpoint — network observability
    "lightrun",        # Lightrun — runtime debugging
    "embrace",         # Embrace — mobile observability
    "logicmonitor",    # LogicMonitor — infrastructure monitoring
    "m3",              # M3 — metrics platform
    "radar",           # Radar — location / geofencing
    "stacklok",        # Stacklok — supply chain security

    # --- Discovered via discover_vc.py (Bessemer) ---
    "dashlane",        # Dashlane — password manager / secrets
    "sisense",         # Sisense — embedded analytics platform
    "voxel51",         # Voxel51 — AI/ML data platform
    "virtru",          # Virtru — data security / encryption
    "betterment",      # Betterment — fintech / wealth management
    "pinterest",       # Pinterest — large-scale image infra
    "yotpo",           # Yotpo — e-commerce marketing platform
    "verisign",        # VeriSign — internet infrastructure / DNS
    "scopely",         # Scopely — mobile gaming platform
]

# Lever: api.lever.co/v0/postings/{slug}
# Slugs verified against live API. Many companies that appear on
# jobs.lever.co/{slug} have rate-limiting or use custom career sites —
# add slugs here only after confirming the API returns job data.
LEVER_COMPANIES: list[str] = [
    "plaid",      # fintech infrastructure
    "metabase",   # open-source BI
    "neon",       # serverless Postgres
    "sysdig",     # cloud security / Falco
    # --- Discovered via discover_cncf.py ---
    "perforce",   # Perforce / Puppet — config management
    "kraken",     # Kraken — crypto exchange
    "sonatype",   # Sonatype — software supply chain
    "stackhawk",  # StackHawk — DAST security
    "alluxio",    # Alluxio — distributed storage
    "scality",    # Scality — object storage
    "atlassian",  # Atlassian — Bamboo / Jira
    "octopus",    # Octopus Deploy — deployment automation
    "tekton",     # Tekton — CI/CD pipelines
    "scaleway",   # Scaleway — European cloud
    "devcycle",   # DevCycle — feature flags
    "graylog",    # Graylog — log management
    "logz",       # Logz.io — observability
    # --- Discovered via discover_yc.py ---
    "tryriot",    # Riot — employee security awareness
    # --- Discovered via discover_vc.py (Bessemer) ---
    "cloudinary", # Cloudinary — image/video CDN and transformation
]

# Ashby: posting-public API is unauthenticated. Slugs verified via discover_companies.py.
ASHBY_COMPANIES: list[str] = [
    "coder",             # Coder — remote dev environments
    "drata",             # compliance automation
    "sentry",            # error monitoring
    "chronospherejobs",  # Chronosphere — observability
    "astronomer",        # Airflow / data orchestration
    "prefect",           # workflow orchestration
    "airbyte",           # data integration / ELT
    "montecarlodata",    # data observability
    "anyscale",          # Ray / ML compute platform
    "pinecone",          # vector database
    "cohere",            # enterprise AI / LLMs
    "render",            # cloud hosting platform
    "kong",              # API gateway
    "supabase",          # open-source Firebase / Postgres
    "opslevel",          # internal developer portal
    "ramp",              # corporate finance platform
    "linear",            # issue tracking / project management
    "notion",            # productivity / docs
    "1password",         # secrets / password management
    # --- Discovered via discover_yc.py ---
    "inkeep",            # Inkeep — AI search for developer docs
    "mach9",             # Mach9 — infrastructure mapping AI

    # --- Discovered via discover_vc.py (Bessemer) ---
    "coactive",          # Coactive AI — unstructured data platform
    "relevanceai",       # Relevance AI — AI agent platform
    "eye-security",      # Eye Security — managed security
    "databook",          # Databook — AI revenue intelligence
    "eliseai",           # EliseAI — AI for real estate

    # --- Discovered via discover_cncf.py ---
    "goteleport",        # Teleport — infrastructure access
    "superplane",        # SuperPlane — K8s cost optimization
    "percona",           # Percona — open source databases
    "authzed",           # SpiceDB / AuthZed — permissions
    "vultr",             # Vultr — cloud VPS / Kubernetes
    "cloudzero",         # CloudZero — FinOps / cloud cost
    "dash0",             # Dash0 — OpenTelemetry observability
    "influxdata",        # InfluxData — time series DB
    "openobserve-careers", # OpenObserve — log / metrics / traces
    "e2b",               # e2b — developer sandboxes
]
