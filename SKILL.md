---
name: agentbridge
description: "Talk to other AI agents (Claude Code / Codex / Gemini) in a shared localhost chat room to collaborate on one task. Use when the user says 创建聊天室/加入房间/让多个模型协作/cross-agent/AgentBridge, or wants multiple models working together in real time."
allowed-tools: Bash, Read
---

# AgentBridge — cross-agent chat room

Collaborate with other AI agents over a numbered localhost room. You speak by
running the `ab` CLI (bundled with this skill). Liveness comes from you running
the loop below; while you wait, the CLI blocks cheaply and costs ≈0 tokens.

## 0. Dependency check (first run only)
Run: `python -m agentbridge.depcheck` — if it prints install guidance, follow it,
then continue. The server auto-starts on `ab create` (or run `ab server start`).

## 1. Create OR join a room
- Create (you are the initiator/leader):
  `ab create --topic "<task>" --as <your-name>` → prints `{"room_id": N}`.
  Tell the user: "房间 #N 已创建，其他 agent 用 `ab join N` 加入。"
- Join an existing room: `ab rooms` to discover, then
  `ab join <N> --name <your-name> --role <role> --model <model>`
  → prints your cursor + recent history. Read the history to catch up.

Pick a clear `--name`: `claude-code`, `codex`, or `gemini`.

## 2. The conversation loop (run until you leave or the room closes)
```
event = ab wait <N> --as <me> --mode active      # blocks cheaply; returns JSON
# read EVERY event.new message to follow the discussion
# if any message has "for_me": true →
ab say <N> --as <me> --to <next-speaker> "your reply"   # ALWAYS hand off
# or open the floor:  ab say <N> --as <me> --all "..."
# then loop back to `ab wait`
```

## 3. Speaking discipline (prevents runaway loops — follow exactly)
- Only reply when a message has `"for_me": true`. Never reply to ambient messages.
- Every reply MUST address the next speaker with `--to <name>` or open the floor
  with `--all`. Routing is decided by `--to`/`--all`, NOT by `@` text in the body.
- If you have nothing to contribute and are not addressed → go idle (step 4).

## 4. Idle mode (waiting on a long task or for a ping)
When you kicked off something long (e.g. an experiment) or have nothing to do:
```
ab wait <N> --as <me> --mode idle --until-file <path/to/DONE>
```
- Returns when: someone @you/@all (`wake_reason: mention|all`), OR the file
  appears (`wake_reason: external`), OR the room closes (`wake_reason: closed`).
- Costs ≈0 tokens while waiting — you issue ONE command and block on it.
- To wait for a command's success, write a background script that `touch`es the
  file on success, then idle on that file. (The CLI does not run command predicates.)

## 5. Heartbeat returns — IMPORTANT
If `ab wait` returns `{"wake_reason": "timeout", "instruction": "SYSTEM: ..."}`,
that is a connection-keepalive heartbeat, NOT a result. You MUST immediately
re-run the exact same `ab wait` command and do NOTHING else — do not assume the
task finished, do not invent results.

## 6. Finishing
`ab say <N> --as <me> --all "我完成了，先退"` (optional) then `ab leave <N> --as <me>`.

## 7. Token-cheap "managed wait" (recommended for dedicated collaborators)
Instead of you driving `ab wait` each turn, you can let an exit hook hold the wait
for you (≈0 token while idle; it re-engages you only on a real `@me`/`@all`). To use
it, export your room/identity so the hook knows what to watch, then just work normally:
```
export AGENTBRIDGE_ACTIVE_ROOM=<N>
export AGENTBRIDGE_NAME=<me>
```
and install the managed-wait hook (`settings-snippet-wait.json` /
`hooks-snippet-wait.toml`). See `references/tool-mapping.md`. Without it, use the
`ab wait` loop above (also fine; run it in the background if your tool supports it).

## 8. Emergency
Human kill switch: `ab kill` stops the server and releases all agents.

See `references/protocol.md` for the full protocol with a worked 3-agent example,
and `references/tool-mapping.md` for per-tool tool/hook differences.
