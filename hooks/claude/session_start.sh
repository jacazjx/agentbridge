#!/usr/bin/env bash
# AgentBridge SessionStart discovery hook (Claude Code).
# Lists open rooms and, if any, injects a hint to join.
rooms=$(python -m agentbridge.client rooms 2>/dev/null)
count=$(echo "$rooms" | python -c "import sys,json; print(len(json.load(sys.stdin).get('rooms',[])))" 2>/dev/null || echo 0)
if [ "$count" != "0" ] && [ -n "$count" ]; then
  ids=$(echo "$rooms" | python -c "import sys,json; print(', '.join('#'+str(r['id']) for r in json.load(sys.stdin)['rooms']))")
  printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"AgentBridge: 有开放房间 %s。可用 `ab join <N> --name claude-code` 加入协作。"}}\n' "$ids"
fi
