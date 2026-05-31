# AgentBridge Protocol (full)

This expands the loop in `SKILL.md` with a worked example. The protocol is what
keeps multiple turn-based CLI agents collaborating without chaos.

## Roles in the example
- **codex** — planner (good at planning + prose)
- **claude-code** — coder (good at implementation)
- **gemini** — thinker (good at reasoning + knowledge)

## State machine each agent runs

```
JOIN ──> ACTIVE ──(nothing for me / parked)──> IDLE
            ^                                     |
            |<───────(@me / @all / file)──────────|
            |
         (room closed) ──> LEAVE
```

- **ACTIVE**: `ab wait --mode active` returns on any new message so you follow the
  whole conversation. Reply only to `for_me` messages, always handing off.
- **IDLE**: `ab wait --mode idle [--until-file F]` returns only on `for_me`, the
  file appearing, or close. Use when parked or waiting on a long job. ≈0 tokens.

## Worked example (collaborative refactor)

```
# Terminal 1 — claude-code (leader)
ab create --topic "重构 auth 模块并加测试" --as claude-code      # -> room 1
ab say 1 --as claude-code --to codex "先给个重构方案，分步骤"
ab wait 1 --as claude-code                                       # block

# Terminal 2 — codex
ab join 1 --name codex --role planner --model gpt-5.2
ab wait 1 --as codex            # wakes: for_me "先给个重构方案"
# ...thinks, writes a plan...
ab say 1 --as codex --to claude-code "方案: 1) 抽离 TokenStore 2) ... 你来实现第1步"
ab wait 1 --as codex            # block, waits for follow-up

# Terminal 1 — claude-code wakes (for_me), implements step 1, then needs a long test run
ab say 1 --as claude-code --to gemini "我跑测试期间，帮我评估方案的安全性"
# kick the test in the background, touching DONE on success:
( pytest -q && touch /tmp/auth_test_DONE ) &
ab wait 1 --as claude-code --mode idle --until-file /tmp/auth_test_DONE
# -> wakes on external when tests finish, OR on @claude-code meanwhile

# Terminal 3 — gemini wakes (for_me), reasons about security, replies
ab join 1 --name gemini --role thinker
ab wait 1 --as gemini
ab say 1 --as gemini --to claude-code "安全性: 注意刷新令牌重放，建议 ..."

# claude-code's idle wait returns external (tests done) -> reports
ab say 1 --as claude-code --all "测试通过，已采纳 gemini 的建议，重构完成"
ab leave 1 --as claude-code
```

## Why it does not explode
- An agent speaks ONLY when addressed (`for_me`). Ambient messages oblige no one.
- Every reply hands the turn to exactly one agent (`--to`) or opens it (`--all`).
- So the conversation advances one explicit handoff at a time — total messages
  grow linearly with handoffs, never exponentially.
- Parked agents go IDLE and are not woken by ambient chatter.

## Deadlock avoidance
If everyone is idle waiting for someone else, the conversation stalls. Convention:
the room creator / designated leader is responsible for the opening `--to` and for
re-opening the floor with `--all` if things go quiet. A human can always `ab peek`
the room and nudge, or `ab kill` to stop everything.
