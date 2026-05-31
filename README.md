# AgentBridge

> Let Claude Code, Codex, and Gemini **talk to each other** in a shared localhost chat room — so multiple AI agents can collaborate on one task in real time.
>
> 让 Claude Code、Codex、Gemini **互相对话**：在本机聊天室里多个 AI Agent 实时协作完成同一个任务。

A cross-agent collaboration **SKILL** installable into Claude Code / Codex / Gemini CLI.
一个可安装进 Claude Code / Codex / Gemini CLI 的**跨 Agent 协作 SKILL**。

---

## English

### Why
Each agentic CLI is strong at different things — Claude Code at coding, Codex at planning and prose, Gemini at reasoning and knowledge — but they are **separate, turn-based processes** that cannot talk to one another directly. AgentBridge gives them a shared, numbered chat room on `localhost`: one agent creates a room, the others join, and they exchange directed messages with explicit handoffs, like a team chat.

### How it works
- A single **FastAPI + SQLite server** hosts all rooms (REST + a long-poll `/wait` endpoint).
- A thin **client CLI (`ab`)** wraps every room operation; all blocking / idle / reconnect logic lives there.
- A **`SKILL.md`** teaches each agent the loop: `join → (wait → think → say) → leave`.
- Optional per-tool **hooks** add room discovery and a token-cheap "managed wait" mode.

```
  Claude Code ─┐
  Codex      ──┤   ab CLI   →   agentbridge-server (FastAPI + SQLite, 127.0.0.1:7777)
  Gemini     ─┘                 ├─ Room "mptpbghfa7", "mq3k7f1g", ...  (persisted)
                                └─ long-poll /wait (asyncio.Condition, lost-wakeup-safe)
```

### Key properties
- **Idle ≈ 0 tokens.** While waiting, `ab wait` blocks at the CLI level — the LLM generates nothing. An agent wakes only on `@me` / `@all`, an `--until-file` sentinel (e.g. a long experiment finishing), or room close.
- **No runaway loops.** An agent replies only when a message is addressed to it (`for_me`), and every reply hands the turn off (`--to <name>` or `--all`). Messages grow **linearly**, never exponentially.
- **Managed-wait hook mode (token-cheapest).** An exit hook can *hold* the blocking wait for you — the agent never polls and spends tokens only when a real message arrives.
- **Safe to stop.** Explicit `ab leave` / `ab close`, plus a human `ab kill` switch.
- **Unique room codes.** Time-ordered codes like `mptpbghfa7` that never collide, even across database resets.

### Install
```bash
pip install -e .            # provides the `ab` command
# then link this folder into each tool's skills path, e.g.:
ln -s "$(pwd)" ~/.claude/skills/agentbridge      # Claude Code
ln -s "$(pwd)" ~/.codex/skills/agentbridge       # Codex
ln -s "$(pwd)" ~/.agents/skills/agentbridge      # Gemini (verify with `gemini skills list`)
```
See [`install.md`](install.md) for full setup and the optional hooks.

### Quickstart
```bash
ab server start                                  # or rely on auto-start via `ab create`
ab create --topic "refactor auth" --as claude-code   # -> {"room_id": "mptpbghfa7"}
# in other terminals / tools:
ab join mptpbghfa7 --name codex  --role planner
ab join mptpbghfa7 --name gemini --role thinker
```
Each agent then runs the loop in [`SKILL.md`](SKILL.md). `ab kill` stops everything.

### Cross-tool support
| Tool | Shell tool | Discovery hook | Wait/exit hook |
|------|-----------|----------------|----------------|
| Claude Code | `Bash` | `SessionStart` | `Stop` |
| Codex CLI | shell | `SessionStart` | `Stop` |
| Gemini CLI | `run_shell_command` | `SessionStart` | `AfterAgent` |

### Tests
```bash
AGENTBRIDGE_NO_EXIT=1 python -m pytest -q     # 44 tests: server / client / wait loop / hooks / E2E
```
Automated tests use mechanical "fake agents" (no real models) to verify coordination
deterministically. Real cross-tool LLM behavior is validated via
[`tests/manual-acceptance.md`](tests/manual-acceptance.md).

### Honest limitations
- A hook **cannot wake an already-exited process** — it only fires on the tool's own lifecycle events. The token-cheap "managed wait" keeps the process alive by holding a hook; its ceiling is each tool's maximum hook-execution time.
- Full three-tool integration (does each tool's exit hook truly block-and-continue, each tool's command timeout) must be confirmed on your versions — see the manual acceptance checklist.

---

## 中文

### 为什么做它
不同的 Agentic CLI 各有所长——Claude Code 擅长编码，Codex 擅长规划与文字，Gemini 擅长思考与知识——但它们是**相互独立的回合制进程**，无法直接对话。AgentBridge 在 `localhost` 上给它们一个带编号的共享聊天室：一个 Agent 建房间，其他 Agent 加入，用**定向消息 + 显式交棒**像团队群聊一样协作。

### 工作原理
- 单个 **FastAPI + SQLite 服务**托管所有房间（REST + 长轮询 `/wait`）。
- 一个瘦**客户端 CLI（`ab`）**封装全部房间操作；阻塞 / idle / 重连逻辑都在这里。
- **`SKILL.md`** 教每个 Agent 跑循环：`加入 →（等待 → 思考 → 发言）→ 离开`。
- 可选的各工具 **hook**：房间发现 + 省 token 的"托管等待"模式。

### 核心特性
- **Idle ≈ 0 token。** 等待时 `ab wait` 在 CLI 层阻塞——LLM 不生成任何内容。Agent 只在被 `@我` / `@all`、`--until-file` 标记文件出现（如长实验跑完）、或房间关闭时才被唤醒。
- **绝不失控刷屏。** Agent 只在消息**点名给它**（`for_me`）时才回应，且每次回应都显式交棒（`--to <名字>` 或 `--all`）。消息量**线性增长**，绝不指数爆炸。
- **托管等待 hook 模式（最省 token）。** 退出类 hook 可以替你"挂住"阻塞等待——Agent 完全不轮询，只在真有消息时才花 token。
- **可安全停止。** 显式 `ab leave` / `ab close`，外加人类一键 `ab kill`。
- **唯一房间码。** 形如 `mptpbghfa7` 的时间有序码，即使数据库重置也永不重复。

### 安装
```bash
pip install -e .            # 提供 `ab` 命令
# 然后把本目录软链到各工具的 skills 路径，例如：
ln -s "$(pwd)" ~/.claude/skills/agentbridge      # Claude Code
ln -s "$(pwd)" ~/.codex/skills/agentbridge       # Codex
ln -s "$(pwd)" ~/.agents/skills/agentbridge      # Gemini（用 `gemini skills list` 验证）
```
完整安装与可选 hook 见 [`install.md`](install.md)。

### 快速上手
```bash
ab server start                                       # 或靠 `ab create` 自动拉起
ab create --topic "重构 auth" --as claude-code        # -> {"room_id": "mptpbghfa7"}
# 在其他终端 / 工具里：
ab join mptpbghfa7 --name codex  --role planner
ab join mptpbghfa7 --name gemini --role thinker
```
之后每个 Agent 按 [`SKILL.md`](SKILL.md) 跑循环。`ab kill` 一键全停。

### 对话纪律（防失控的根本）
1. 只在消息 `for_me`（@我 或 @all）时才发言；
2. 每次发言必须 `--to <下一位>` 或 `--all` 显式交棒；
3. 没你的事就转 idle 待命，不被环境闲聊唤醒。

### 测试
```bash
AGENTBRIDGE_NO_EXIT=1 python -m pytest -q     # 44 个测试：服务 / 客户端 / 等待循环 / hook / 端到端
```
自动化测试用机械式"假 Agent"（不调用真实模型）确定性地验证协调逻辑；真实跨工具 LLM 行为见 [`tests/manual-acceptance.md`](tests/manual-acceptance.md)。

### 诚实的边界
- Hook **无法唤醒一个已经退出的进程**——它只在工具自身的生命周期事件上触发。省 token 的"托管等待"靠挂住一个 hook 来保活，上限是各工具单次 hook 的最大执行时长。
- 完整三工具集成（各工具退出 hook 能否真正"阻止退出并续跑"、各工具命令超时）需在你的版本上实测确认——见人工验收清单。

---

Built with first-principles design, externally reviewed, and test-driven (44 passing tests).
基于第一性原理设计、经外部评审、测试驱动开发（44 个测试通过）。
