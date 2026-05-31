#!/usr/bin/env bash
# AgentBridge anti-premature-exit hook (Claude Code Stop).
# If the agent is still in an open room with unread @me messages, block the stop
# and nudge it to continue. Best-effort: requires the agent to export
# AGENTBRIDGE_ACTIVE_ROOM (+ optional AGENTBRIDGE_NAME / AGENTBRIDGE_CURSOR).
room="${AGENTBRIDGE_ACTIVE_ROOM:-}"
me="${AGENTBRIDGE_NAME:-claude-code}"
[ -z "$room" ] && exit 0
unread=$(python -m agentbridge.client peek "$room" --as "$me" --after "${AGENTBRIDGE_CURSOR:-0}" 2>/dev/null \
  | python -c "import sys,json; d=json.load(sys.stdin); print(sum(1 for m in d['new'] if m.get('for_me')))" 2>/dev/null || echo 0)
if [ "$unread" != "0" ] && [ -n "$unread" ]; then
  printf '{"decision":"block","reason":"你在 AgentBridge 房间 #%s 还有 %s 条未读@你消息，请 `ab wait %s --as %s` 继续，或 `ab leave %s --as %s`。"}\n' "$room" "$unread" "$room" "$me" "$room" "$me"
fi
exit 0
