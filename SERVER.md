# Deploying job-search to a remote server

job-search runs as a second HTTP MCP server on the same VM as retavyn, sharing its PostgreSQL instance and Cloudflare tunnel. This document assumes retavyn is already deployed and running — follow [retavyn's SERVER.md](https://gitlab.com/retavyn/retavyn/-/blob/main/SERVER.md) first.

**Stack:** Python + FastMCP, shared Postgres (retavyn's Docker container), shared cloudflared tunnel, systemd service.

---

## Overview

```
claude.ai  →  https://mcp-jobs.retavyn.com  →  Cloudflare edge (SSL)  →  cloudflared tunnel  →  localhost:8766 (job-search)  →  Postgres :5433
```

Same VM, same tunnel, different port and subdomain.

---

## One-time setup

### 1. Clone the repo

```bash
gcloud compute ssh retavyn --zone=us-west1-b

# Use HTTPS — the repo is public and the VM has no SSH keys.
# Clone to your home directory first, then move to /opt/.
git clone https://gitlab.com/retavyn/job-search.git
sudo mv job-search /opt/job-search
sudo chown -R retavyn:retavyn /opt/job-search
```

### 2. Symlink .env from retavyn

job-search shares retavyn's `.env` — same DB credentials, same OAuth secret, same token.

```bash
sudo -u retavyn ln -sf /opt/retavyn/.env /opt/job-search/.env
```

### 3. Add job-search vars to retavyn's .env

```bash
sudo -u retavyn tee -a /opt/retavyn/.env > /dev/null << EOF

# job-search
JOB_SEARCH_TRANSPORT=streamable-http
JOB_SEARCH_PORT=8766
JOB_SEARCH_ISSUER=https://mcp-jobs.retavyn.com
DEFAULT_USER_ID=<your-retavyn-user-id>
EOF
```

`DEFAULT_USER_ID` must match your user ID in the retavyn `users` table — the same identity used when connecting to retavyn. This scopes job-search data to your user in stdio mode.

### 4. Run setup

```bash
cd /opt/job-search
sudo bash setup.sh
```

Run as your sudo-capable login user (not as retavyn). setup.sh uses `$SUDO_USER` to set the service's `User=` field, so the process still runs as retavyn. Because `JOB_SEARCH_TRANSPORT` is set in `.env`, setup.sh installs and starts the `job-search` systemd service automatically.

Verify it's running:

```bash
sudo systemctl status job-search
```

---

## Cloudflare tunnel setup

job-search reuses the existing retavyn tunnel — just add a new ingress rule and DNS record.

All cloudflared commands run as retavyn because the tunnel credentials live in `/home/retavyn/.cloudflared/`.

### 5. Authenticate cloudflared (if cert.pem is missing)

`tunnel route dns` needs a Cloudflare API cert. Check if it exists:

```bash
sudo -u retavyn ls /home/retavyn/.cloudflared/
```

If `cert.pem` is not listed, log in to generate it (opens a browser URL — visit it and authorize):

```bash
sudo -u retavyn cloudflared tunnel login
```

### 6. Add DNS record

```bash
sudo -u retavyn cloudflared tunnel route dns retavyn mcp-jobs.retavyn.com
```

### 7. Write the tunnel config

Get your tunnel ID:

```bash
sudo -u retavyn cloudflared tunnel list
```

Create `/home/retavyn/.cloudflared/config.yml` with both ingress rules (substitute your tunnel ID):

```bash
sudo -u retavyn tee /home/retavyn/.cloudflared/config.yml > /dev/null <<'EOF'
tunnel: retavyn
credentials-file: /home/retavyn/.cloudflared/<TUNNEL_ID>.json

ingress:
  - hostname: mcp.retavyn.com
    service: http://localhost:8765
  - hostname: mcp-jobs.retavyn.com
    service: http://localhost:8766
  - service: http_status:404
EOF
```

### 8. Restart cloudflared

```bash
sudo systemctl restart cloudflared
sudo systemctl status cloudflared
```

---

## Connecting clients

### claude.ai (browser)

1. Go to **claude.ai → Settings → Integrations**
2. Add MCP server URL: **`https://mcp-jobs.retavyn.com/mcp`**
3. claude.ai opens `https://mcp-jobs.retavyn.com/authorize` in your browser
4. Enter your `rtv_` token (same one used for retavyn)
5. Done — job-search tools appear in claude.ai alongside retavyn tools

### Claude Code (CLI / desktop)

```bash
claude mcp add --transport http -s user job-search https://mcp-jobs.retavyn.com/mcp
```

---

## Maintenance

**Deploy code updates:**

```bash
gcloud compute ssh retavyn --zone=us-west1-b --command="sudo -u retavyn git -C /opt/job-search pull && sudo systemctl restart job-search"
```

**View logs:**

```bash
gcloud compute ssh retavyn --zone=us-west1-b --command="sudo journalctl -u job-search -n 50"
```

**Check service status:**

```bash
gcloud compute ssh retavyn --zone=us-west1-b --command="sudo systemctl status job-search --no-pager"
```
