# A1 Step 4 详细实操指南：实测观察、数据分析与撰写 `writeup.md`

> 目标：真正用好你刚造出来的 **Mads-Lens** 观测台，跑一组有代表性的真实任务、用数据拆解 Coding Agent 的系统瓶颈，并产出高质量的 `assignment1/writeup.md`——为接下来 **A2（自建 Agent Loop）** 和 **A3（Token 极致优化）** 沉淀第一手设计依据。

---

## 为什么 Step 4 很重要？

在 CS2680 中，A1 的名字叫 **`Mads-Lens: Watch the agent work`**。  
写完前后端只是造好了“显微镜”；**Step 4 才是真正透过显微镜做系统观测的环节**。通过这一步，你要把“感觉 Agent 有点慢/有点贵”变成精确的工程数据（例如：*首轮单是 System Prompt + MCP 工具列表就占了 109k Cache Creation Token，花了 $0.68*）。

下面按 **4 个小步**完成 Step 4。

---

## 4.1 跑 3 类代表性实测任务（采集 `.jsonl` 轨迹样本）

启动前后端（后端 `8000`，前端 `5173`），用你的 Mads-Lens 分别跑下面 **3 组任务**，所有原始轨迹会自动落盘到 `assignment1/sessions/*.jsonl`：

### 任务 A：单轮代码阅读（观察“冷启动”成本）
- **Prompt 示例**：`读取 backend/main.py 和 backend/runner.py，总结所有 API 接口和事件流转过程`
- **权限模式**：`default`（只读工具即可完成）
- **重点观察**：
  - 第 1 轮没有任何历史上下文时，`cache_creation_input_tokens` 和 `ttft_ms` 是多少？
  - Agent 调用了哪些工具（`Read` / `Glob` / `Grep`）？是一次并发读多个文件，还是串行一个一个读？

### 任务 B：多轮 `--resume` 迭代（观察“缓存命中”与上下文增长）
- **操作**：在任务 A 跑完后，**不要点新建会话**，直接在同一会话里追问 2 轮：
  - 第 2 轮：`把刚才的接口总结画成一张 Mermaid 时序图`
  - 第 3 轮：`检查 runner.py 里有没有潜在的内存泄漏或边界 Bug`
- **重点观察**：
  - 第 2、3 轮顶部遥测栏的 **缓存命中率（Cache %）** 是否大幅飙升（通常可达 90%+）？
  - 对比第 1 轮与第 2 轮的**单轮费用**和 **TTFT（首字延迟）** 差了多少？

### 任务 C：Subagent 嵌套 + 权限边界对比（观察复杂编排与失败模式）
- **Prompt 示例**：`使用 Explore 子代理全面梳理 assignment1 的前后端架构，并尝试运行 ls -la 检查 sessions 目录`
- **对比测试**：
  - 先用 `default` 跑一次，观察 `Bash` 被拦截时的 `permission_denials` 提示卡片，以及 Agent 遇到拒绝后的反应（是否会反复重试或放弃）。
  - 再切到 `bypassPermissions` 跑一次，观察 Subagent 内部派生了多少步工具调用、耗时多久、是否成功完成。

---

## 4.2 用脚本定量分析 `sessions/*.jsonl`（用数据说话）

不要只凭肉眼估数字！在终端运行下面这段小脚本，一键统计 `assignment1/sessions/` 下所有会话的核心系统指标（可直接把输出表格粘进 `writeup.md`）：

```bash
python3 -c '
import json, glob
from collections import Counter
from pathlib import Path

for path in sorted(glob.glob("assignment1/sessions/*.jsonl")):
    sid = Path(path).stem[:8]
    tools = Counter()
    errors = 0
    turns = 0
    cost = 0.0
    dur_ms = 0
    inp = out = c_read = c_write = 0
    denials = 0
    subagent_events = 0

    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            evt = json.loads(line)
            t = evt.get("type")
            if evt.get("parent_tool_use_id"):
                subagent_events += 1
            if t == "assistant" and isinstance(evt.get("message"), dict):
                for b in evt["message"].get("content", []):
                    if b.get("type") == "tool_use":
                        tools[b.get("name", "unknown")] += 1
            elif t == "user" and isinstance(evt.get("message"), dict):
                for b in evt["message"].get("content", []):
                    if b.get("type") == "tool_result" and b.get("is_error"):
                        errors += 1
            elif t == "result":
                turns += evt.get("num_turns") or 0
                cost += evt.get("total_cost_usd") or 0.0
                dur_ms += evt.get("duration_ms") or 0
                u = evt.get("usage") or {}
                inp += u.get("input_tokens") or 0
                out += u.get("output_tokens") or 0
                c_read += u.get("cache_read_input_tokens") or 0
                c_write += u.get("cache_creation_input_tokens") or 0
                denials += len(evt.get("permission_denials") or [])

    total_in = inp + c_read + c_write
    hit = (c_read / total_in * 100) if total_in else 0.0
    print(f"=== Session {sid} ===")
    print(f"  Turns: {turns} | Duration: {dur_ms/1000:.1f}s | Cost: ${cost:.4f}")
    print(f"  Tokens: in={inp}, cache_write={c_write}, cache_read={c_read} (hit={hit:.1f}%), out={out}")
    print(f"  Tools: {dict(tools)} | ToolErrors: {errors} | PermissionDenials: {denials} | SubagentEvents: {subagent_events}\n")
'
```

---

## 4.3 准备 5 张核心截图

在 `assignment1/` 下新建 `screenshots/` 文件夹，截取下面 5 张最能体现你工作量的画面：

1. `01-overview.png`：完整主界面全景（顶部遥测栏 + 左侧历史/可拖拽大纲 + 主时间线 + 底部悬浮输入坞）。
2. `02-tool-card.png`：展开一张工具调用卡片，展示 `Input` JSON 与 `Result` 返回结果的配对。
3. `03-subagent-tree.png`：展示 Subagent 内部多步调用缩进嵌套的树状视图（含收起/展开按钮）。
4. `04-permission-denial.png`：展示无头模式下工具被权限策略拦截时的黄色告警卡片与底部权限选择器。
5. `05-light-dark.png`：浅色模式 / 深色模式对比图（展示你的 Apple HIG 自适应设计亮点）。

---

## 4.4 撰写 `assignment1/writeup.md`（可直接套用的结构模板）

按课程要求，在 `assignment1/writeup.md` 中整理你的设计、截图与实测洞察。可以直接参考下面的结构填充内容：

```markdown
# Assignment 1: Mads-Lens — Watch the Agent Work

## 1. 系统架构与实现概览
- 简述整体数据流：React + Vite 前端 ←(HTTP/SSE)→ FastAPI 异步后端 ←(stdout/stderr NDJSON)→ Claude Code CLI → `sessions/*.jsonl` 归档。
- 关键工程设计点：
  - **防丢事件广播**：后端用 `snapshot + asyncio.Queue` 解决 `POST /runs` 到 `GET /stream` 之间的时间差。
  - **大 JSON 防溢出**：将 Python `StreamReader` 行缓冲从默认 64KB 调大到 10MB，避免读大文件触发 `LimitOverrunError`。
  - **纯函数事件归并**：前端只存原始 `RawEvent[]`，通过 `parseEvents()` 实时派生轨迹树与统计，实时直播与历史回放共用一套逻辑。

## 2. 界面展示与亮点特性
（嵌入 `screenshots/01-overview.png` ~ `05-light-dark.png` 并配一句说明）
- 超出基础要求的亮点：
  1. 可上下拖拽调节高度并持久化记忆的「调用大纲（Outline）」
  2. 基于 Apple HIG 规范重构的双外观（浅色/深色自适应）与 Liquid Glass 浮动工具栏/输入坞，支持折叠侧边栏
  3. 无头模式权限策略切换（`default` / `acceptEdits` / `bypassPermissions`）与 `permission_denials` 拦截明细告警
  4. 原始 `.jsonl` 实时落盘、离线回放与一键 `--resume` 多轮续接

## 3. 实测数据分析（System Observations）
（粘贴 4.2 脚本跑出的 3 组任务数据对比表，并重点回答以下 4 个系统问题：）

### 3.1 Token 都花在了哪里？
- 例：首轮简单对话就会产生约 100k+ 的 `cache_creation_input_tokens`，主要来自庞大的 System Prompt、Skills 列表和挂载的 MCP 工具 Schema（100+ 工具定义）。
- 结论：**工具定义膨胀是 Coding Agent 冷启动最主要的 Token 成本来源之一**。

### 3.2 Prompt Cache 命中率与多轮续接效果
- 对比第 1 轮（Cache Write）与第 2、3 轮（Cache Read）的命中率与费用变化。
- 思考：什么操作会破坏前缀缓存导致重新计算？

### 3.3 耗时与性能瓶颈在哪里？
- 拆解 `ttft_ms`（首字延迟）、总耗时 `duration_ms` 与工具执行轮数。
- 思考：耗时主要卡在单次长 Prefill、串行工具往返次数，还是 Subagent 分支？

### 3.4 无头模式的权限与失败模式
- 记录我们在无头模式下观察到的真实问题：默认 `default` 模式下无法弹出终端授权框，导致 `Bash` 等工具直接触发 `This command requires approval`，Agent 甚至会反复提示用户去点不存在的弹窗。
- 说明通过透传权限模式参数或项目级 `.claude/settings.local.json` 白名单解决的权衡（自动化 vs. 安全性）。

## 4. 对后续 A2 / A3 的启发
- **对 A2（Mads-Loop 自建 Agent Loop）**：只注册精简核心工具（如 `Read` / `Write` / `Edit` / `Bash` / `Grep`），先把上下文基线压下来，并保留相同的 `.jsonl` 日志格式直接复用 Mads-Lens 做调试！
- **对 A3（Mads-Opt 极致优化）**：重点优化方向已非常明确——① 精简工具 Schema 与按需加载；② 稳定前缀最大化 Prompt Caching 命中；③ 截断/压缩超长工具输出；④ 合理利用 Subagent 隔离脏上下文。
```

---

## 5. A1 结课最终验收 Checklist

提交或进入 A2 之前，逐项打勾确认：

- [ ] `assignment1/backend/` 与 `assignment1/frontend/` 均可一键启动，无报错
- [ ] `assignment1/sessions/` 下保存了至少 2～3 份完整的真实运行 `.jsonl` 归档
- [ ] `assignment1/screenshots/` 包含清晰的核心界面截图
- [ ] `assignment1/writeup.md` 已完成，包含架构说明、截图、定量数据表与 4 个系统观察结论
- [ ] （可选）写一份简短的 `assignment1/README.md`，记录前后端启动命令，方便以后回头复用
