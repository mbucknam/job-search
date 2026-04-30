#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

# Load .env so transport/port vars are available for the systemd block below
if [[ -f .env ]]; then
  set -a; source .env; set +a
fi

python3 -m venv venv
venv/bin/pip install -e .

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
