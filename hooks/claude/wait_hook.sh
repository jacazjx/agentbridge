#!/usr/bin/env bash
# AgentBridge "managed wait" hook (Claude Code Stop).
# Blocks (≈0 token) until an @me/@all message arrives, then injects it and makes
# the agent continue; allows the agent to stop when the room is closed or it left.
# Re-fires automatically each turn, so the agent never has to poll.
# Requires the agent to export AGENTBRIDGE_ACTIVE_ROOM (+ optional AGENTBRIDGE_NAME).
room="${AGENTBRIDGE_ACTIVE_ROOM:-}"
me="${AGENTBRIDGE_NAME:-claude-code}"
[ -z "$room" ] && exit 0
python -m agentbridge.client hookwait "$room" --as "$me" --format claude \
  --max-wait "${AGENTBRIDGE_HOOK_MAXWAIT:-25}"
exit 0
