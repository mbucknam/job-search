#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

# Load .env so transport/port vars are available for the systemd block below
if [[ -f .env ]]; then
  set -a; source .env; set +a
fi

python3 -m venv venv
venv/bin/pip install -e .

# Install job-bot systemd timer (always — runs daily on the VM)
# Job-bot runs as the owner of the working directory, not the sudo-invoking user.
BOT_SERVICE_USER=$(stat -c '%U' "$(pwd)")
BOT_SERVICE=/etc/systemd/system/job-bot.service
BOT_TIMER=/etc/systemd/system/job-bot.timer

sudo tee "$BOT_SERVICE" > /dev/null <<EOF
[Unit]
Description=Job bot — daily ATS scraper with Claude scoring and ntfy digest
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=${BOT_SERVICE_USER}
WorkingDirectory=$(pwd)
EnvironmentFile=$(pwd)/.env
ExecStart=$(pwd)/venv/bin/python -m job_bot.run
StandardOutput=journal
StandardError=journal
EOF

sudo tee "$BOT_TIMER" > /dev/null <<EOF
[Unit]
Description=Run job-bot daily at 8am UTC

[Timer]
OnCalendar=*-*-* 08:00:00 UTC
Persistent=true

[Install]
WantedBy=timers.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now job-bot.timer
echo "job-bot timer installed — runs daily at 08:00 UTC"
echo "  Manual run: sudo systemctl start job-bot"
echo "  Logs:       journalctl -u job-bot -f"

if [[ "${JOB_SEARCH_TRANSPORT}" == "sse" || "${JOB_SEARCH_TRANSPORT}" == "streamable-http" ]]; then
  PORT="${JOB_SEARCH_PORT:-8766}"
  # SERVICE_USER: use $SUDO_USER (the invoking user when run via sudo) if set,
  # otherwise fall back to $USER. This ensures the service runs as the app user
  # (e.g. retavyn) even when setup.sh itself is invoked with sudo.
  SERVICE_USER="${SUDO_USER:-$USER}"
  SERVICE_FILE=/etc/systemd/system/job-search.service
  sudo tee "$SERVICE_FILE" > /dev/null <<EOF
[Unit]
Description=job-search MCP server
After=network.target

[Service]
User=${SERVICE_USER}
WorkingDirectory=$(pwd)
EnvironmentFile=$(pwd)/.env
ExecStartPre=-/bin/fuser -k ${PORT}/tcp
ExecStart=$(pwd)/venv/bin/python main.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
  sudo systemctl daemon-reload
  sudo systemctl enable job-search
  sudo systemctl restart job-search
  echo "job-search service installed and started on port ${PORT}"
else
  echo "Done. Run: venv/bin/python main.py"
fi
