#!/usr/bin/env bash
# Spin up the Node.js backend and Next.js frontend together.

set -euo pipefail

cleanup() {
  if [[ -n "${BACKEND_PID:-}" ]] && ps -p "$BACKEND_PID" >/dev/null 2>&1; then
    kill "$BACKEND_PID" || true
  fi
  if [[ -n "${FRONTEND_PID:-}" ]] && ps -p "$FRONTEND_PID" >/dev/null 2>&1; then
    kill "$FRONTEND_PID" || true
  fi
}

trap cleanup EXIT INT TERM

(
  cd backend
  if [[ ! -d node_modules ]]; then
    echo "Installing backend dependencies..."
    npm install
  else
    if ! npm ls cors >/dev/null 2>&1; then
      echo "Installing updated backend dependencies..."
      npm install
    fi
  fi
  echo "Starting backend relay"
  npm run start
) &
BACKEND_PID=$!

(
  cd frontend
  echo "Starting frontend on http://localhost:3000"
  npm run dev
) &
FRONTEND_PID=$!

pids=($BACKEND_PID $FRONTEND_PID)

while :; do
  for idx in "${!pids[@]}"; do
    pid="${pids[$idx]}"
    if ! kill -0 "$pid" >/dev/null 2>&1; then
      wait "$pid"
      exit $?
    fi
  done
  sleep 1
done
