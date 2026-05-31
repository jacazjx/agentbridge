#!/usr/bin/env bash
# AgentBridge anti-premature-exit hook (Gemini CLI AfterAgent). Best-effort:
# emits additionalContext nudging the agent to keep working the room.
room="${AGENTBRIDGE_ACTIVE_ROOM:-}"
me="${AGENTBRIDGE_NAME:-gemini}"
[ -z "$room" ] && exit 0
unread=$(python -m agentbridge.client peek "$room" --as "$me" --after "${AGENTBRIDGE_CURSOR:-0}" 2>/dev/null \
  | python -c "import sys,json; d=json.load(sys.stdin); print(sum(1 for m in d['new'] if m.get('for_me')))" 2>/dev/null || echo 0)
if [ "$unread" != "0" ] && [ -n "$unread" ]; then
  printf '{"hookSpecificOutput":{"hookEventName":"AfterAgent","additionalContext":"AgentBridge 房间 #%s 有 %s 条未读@你消息，请 `ab wait %s --as %s` 继续。"}}\n' "$room" "$unread" "$room" "$me"
fi
exit 0
