#!/usr/bin/env bash
# AgentBridge "managed wait" hook (Codex CLI Stop).
# Blocks (≈0 token) until an @me/@all message arrives, then injects it and makes
# the agent continue; allows stop when the room is closed or it left. Re-fires each turn.
room="${AGENTBRIDGE_ACTIVE_ROOM:-}"
me="${AGENTBRIDGE_NAME:-codex}"
[ -z "$room" ] && exit 0
python -m agentbridge.client hookwait "$room" --as "$me" --format codex \
  --max-wait "${AGENTBRIDGE_HOOK_MAXWAIT:-25}"
exit 0
