# Manual Acceptance Checklist (real 3-tool run)

Automated tests cover the mechanism with fake agents. This checklist validates the
real cross-tool LLM behavior, which cannot be fully automated. Record actual
results — especially which tools' exit-hooks really block (best-effort).

## Setup
- [ ] `pip install -e ./agentbridge` (or venv); `ab server status` prints not-running.
- [ ] Skill linked into Claude Code / Codex / Gemini; hooks merged (optional).

## Scenario
1. [ ] **Terminal 1 (Claude Code)**: invoke the skill, then
       `ab create --topic "refactor auth + add tests" --as claude-code` → note room **#N**.
2. [ ] **Terminal 2 (Codex)**: `ab join N --name codex --role planner`.
       **Terminal 3 (Gemini)**: `ab join N --name gemini --role thinker`.
3. [ ] claude-code: `ab say N --as claude-code --to codex "给个重构方案"` then
       `ab wait N --as claude-code`.
4. [ ] Verify **codex wakes** (its `wait` returns the `for_me` message), replies
       with `--to claude-code`, and **gemini stays idle** (not woken by the codex↔cc traffic).
5. [ ] claude-code kicks a fake long job and idles on it:
       `( sleep 30; touch /tmp/ab_DONE ) &` then
       `ab wait N --as claude-code --mode idle --until-file /tmp/ab_DONE`.
       - [ ] Confirm **≈0 token usage** while waiting (the turn is one blocked tool call).
       - [ ] Confirm it **wakes with `wake_reason: external`** when the file appears.
6. [ ] Meanwhile @claude-code from another agent → confirm idle also wakes on `mention`.
7. [ ] `ab close N --as claude-code` → confirm every agent's `ab wait` returns `closed`
       and they leave cleanly.
8. [ ] `ab kill` → confirm `ab server status` shows not-running.

## Record
- [ ] Did Claude Code's `Stop` hook block exit on unread @me? (expected: yes)
- [ ] Did Codex's `Stop` hook block exit? (record actual)
- [ ] Did Gemini's `AfterAgent` hook re-engage the agent? (record actual)
- [ ] Any per-tool max command timeout that triggered a `--max-wait` heartbeat? Note the value.
