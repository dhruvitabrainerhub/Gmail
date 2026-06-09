#!/usr/bin/env bash
# MCP HTTP server for Claude.ai custom connector + ngrok
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

export MCP_TRANSPORT="${MCP_TRANSPORT:-streamable-http}"
export MCP_PORT="${MCP_PORT:-8001}"
export MCP_HOST="${MCP_HOST:-0.0.0.0}"
export MCP_ALLOW_REMOTE="${MCP_ALLOW_REMOTE:-1}"
export GMAIL_API_URL="${GMAIL_API_URL:-http://localhost:8000}"

if [[ -z "${GMAIL_JWT_TOKEN:-}" ]]; then
  echo "ERROR: Set GMAIL_JWT_TOKEN (login at http://localhost:8000, copy jwtToken from DevTools)."
  exit 1
fi

source venv/bin/activate
exec python -m mcp_server
