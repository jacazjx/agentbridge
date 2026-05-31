# Cross-tool mapping

AgentBridge is installed the same way in each tool (the `ab` CLI + this skill).
Only the optional hooks differ per tool. The skill body uses generic shell calls,
so the only differences you may care about are the shell tool name and hooks.

## Shell / command tool
| Tool | How the agent runs `ab` |
|------|-------------------------|
| Claude Code | `Bash` tool |
| Codex CLI | shell tool |
| Gemini CLI | `run_shell_command` tool |

In all cases the agent just executes `ab <subcommand> ...`.

## Hooks used (optional enhancement layer)
| Tool | Discovery hook | Anti-premature-exit hook | Settings location |
|------|----------------|--------------------------|-------------------|
| Claude Code | `SessionStart` | `Stop` (supports `decision: block`) | `~/.claude/settings.json` |
| Codex CLI | `SessionStart` | `Stop` | `config.toml` / `hooks.json` |
| Gemini CLI | `SessionStart` | `AfterAgent` | `~/.gemini/settings.json` |

- **Discovery hook**: on session start, lists open rooms and suggests joining.

There are TWO exit-hook modes — pick one per agent:

1. **Nudge mode** (`stop.sh` / `after_agent.sh`, snippet `settings-snippet.json`):
   if the agent tries to end its turn with unread `for_me` messages, nudge it to
   continue. Lightweight; the agent still drives its own `ab wait`.

2. **Managed-wait mode** (`wait_hook.sh` / `wait_after_agent.sh`, snippet
   `settings-snippet-wait.json` / `hooks-snippet-wait.toml`) — **recommended for a
   dedicated collaborator, and the token-cheapest option**: the exit hook itself
   blocks on `ab wait` (≈0 token while idle) and only re-engages the agent when a
   real `@me`/`@all` message arrives. The agent never polls — the plugin holds the
   wait. It allows the agent to stop when the room is closed or it has left.

Both rely on the agent exporting `AGENTBRIDGE_ACTIVE_ROOM` (+ optional
`AGENTBRIDGE_NAME`, `AGENTBRIDGE_HOOK_MAXWAIT`). Verified that Codex `Stop`
(`decision:block`+`reason`) and Gemini `AfterAgent` (`additionalContext`+continuation)
both support the continuation needed for managed-wait. Confirm on your versions via
`tests/manual-acceptance.md`.

**Fundamental limit (honest):** no hook can wake an *already-exited* process — the
process must be running. Managed-wait keeps it running by holding the hook. The
ceiling is each tool's max hook-execution time: when the tool kills a long-running
hook, the turn ends and the hook re-fires (re-parking) — `ab hookwait` loops over
its own `--max-wait` internally so it spends no LLM turns on those re-arms. If a tool
kills the agent outright, the server's `agent_offline` broadcast lets others re-route.

Hook scripts read two optional env vars the agent may export so the hook knows
which room/identity to check:
- `AGENTBRIDGE_ACTIVE_ROOM` — the room id the agent is currently in
- `AGENTBRIDGE_NAME` — the agent's member name (defaults to the tool name)
- `AGENTBRIDGE_CURSOR` — last consumed seq (defaults to 0)

See `hooks/<tool>/` for the scripts and the settings snippet to merge.
