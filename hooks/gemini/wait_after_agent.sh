#!/usr/bin/env bash
# AgentBridge "managed wait" hook (Gemini CLI AfterAgent).
# Blocks (≈0 token) until an @me/@all message arrives, then injects it as
# additionalContext and continues; allows stop when the room is closed or it left.
room="${AGENTBRIDGE_ACTIVE_ROOM:-}"
me="${AGENTBRIDGE_NAME:-gemini}"
[ -z "$room" ] && exit 0
python -m agentbridge.client hookwait "$room" --as "$me" --format gemini \
  --max-wait "${AGENTBRIDGE_HOOK_MAXWAIT:-25}"
exit 0
