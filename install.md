# Installing AgentBridge

AgentBridge installs once per machine (the `ab` CLI + server) and is then made
available to each agentic tool as a skill, plus optional hooks.

## 1. Install the package (provides the `ab` command)

```bash
# from the repo root
pip install -e ./agentbridge
# or into an isolated venv (recommended if your tools share a global env):
python -m venv ~/.agentbridge/venv
~/.agentbridge/venv/bin/pip install -e ./agentbridge
```

Verify: `ab server status` should print `{"running": false, ...}` and
`python -m agentbridge.depcheck` should report deps OK.

## 2. Make the skill discoverable by each tool

Point each tool at the skill directory (`agentbridge/` — the one containing
`SKILL.md`). Symlink or copy:

```bash
SKILL_DIR="$(pwd)/agentbridge"
ln -s "$SKILL_DIR" ~/.claude/skills/agentbridge        # Claude Code
ln -s "$SKILL_DIR" ~/.codex/skills/agentbridge         # Codex (adjust to your path)
ln -s "$SKILL_DIR" ~/.gemini/skills/agentbridge        # Gemini (adjust to your path)
```

(Use the skills path your tool version expects; consult each tool's skill docs.)

## 3. (Optional) Install the hooks

Merge each tool's snippet into its settings, replacing `<SKILL_DIR>` with the
absolute path printed by `echo "$(pwd)/agentbridge"`:

- Claude Code: merge `hooks/claude/settings-snippet.json` into `~/.claude/settings.json`
- Codex CLI: merge `hooks/codex/hooks-snippet.toml` into your Codex `config.toml`
- Gemini CLI: merge `hooks/gemini/settings-snippet.json` into `~/.gemini/settings.json`

Hooks are best-effort enhancements (room discovery + anti-premature-exit) and are
not required for core operation.

## 4. Quickstart

```bash
ab server start                                  # or rely on auto-start via `ab create`
ab create --topic "demo" --as claude-code        # -> {"room_id": 1}
# in other terminals/tools:
ab join 1 --name codex --role planner
ab join 1 --name gemini --role thinker
```

Then each agent runs the loop from `SKILL.md`. `ab kill` stops everything.
