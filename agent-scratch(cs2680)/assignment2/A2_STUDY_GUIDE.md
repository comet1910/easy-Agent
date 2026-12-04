# CS2680 Assignment 2 (`Mads-Loop`) 专项学习与实战指南

> 主题：**Mads-Loop: Build an agent harness**  
> 定位：脱离 A1 中的黑盒 CLI（Claude Code），从零亲手构建一个最小化但可实战的 Coding Agent 运行时（Harness），并用 **SWE-bench Pro**（或等价自动化评测集）进行端到端评测、失败诊断与迭代改进。

---

## 一、 A2 的目标是什么？

在 CS2680 的“Mads 五连栈”中，A1 让你**观察**工业级 Agent 是怎么工作的，而 A2 要求你**亲手造一个 Agent Harness**。

课程的核心洞察是：**Agent 本质上就是一个套在循环里的模型（a model in a loop）**，但真正决定它能否解出真实工程任务的，是外层 **Harness** 的工程质量——工具接口、上下文管理、错误恢复、终止条件与评测闭环。

> **CS2680 官方核心警示**：课程提供的 Part 0 / Part 1 基础设计（界面、工具、工作流、Prompt）只是**一种起点设计，而不是标准答案（DO NOT TRUST IT）**。完全照搬默认设计很可能会在真实任务上失败；你必须用真实任务实测、通过日志诊断瓶颈，并主动重构它。

完成 A2 后，你应该达到以下 **5 个核心目标**：

1. **吃透 Agent Control Loop 闭环**：亲手实现“组装 Prompt 与历史 → 调用 OpenAI 兼容模型 API → 解析 Tool Call → 本地/容器执行工具 → 回填 Observation → 判断终止或重试”的完整控制流。
2. **掌握面向模型的工具系统设计（Tool Design）**：设计机器可读的 JSON Schema，实现文件读写、代码搜索与 Shell 执行等核心工具，并处理好畸形 JSON 参数、命令超时、超长输出截断与工具报错兜底。
3. **建立上下文与状态管理直觉**：管理多轮消息历史，防止上下文无限膨胀或陷入重复调用死循环，合理设置步数上限（Max Steps）与 API 重试策略。
4. **建立可量化的评测与归因能力**：通过自动化脚本在真实编程任务集（SWE-bench Pro 或本地 Eval Set）上跑出 Patch 与基线指标（成功率、Token、费用、耗时、步数），并能用日志证据区分**“Harness 缺陷导致的失败”**与**“任务本身不可解”**。
5. **打通 A1 → A2 → A3 链路**：输出严格结构化的 `.jsonl` 运行轨迹日志，既可被评测脚本解析，也能接入 A1 的 `Mads-Lens` 做可视化复盘，同时沉淀一套稳定的 Baseline Benchmark，作为 A3（极致成本与准确率优化）的起点。

---

## 二、 我需要完成什么？（任务与交付物）

### 1. 核心功能需求（Baseline）

| 模块 | 需要实现的能力 |
| :--- | :--- |
| **Model API 适配层** | 对接 OpenAI 兼容的 Chat Completions / Tool Calling 接口（课程指定经 `api.cs2680.com` 调用 `qwen3.6-35b-a3b`；自学可无缝替换为任意支持 Tool Use 的兼容模型 API）。 |
| **核心 Agentic Loop** | 维护对话消息列表与循环状态；每轮请求模型、解析返回的 `tool_calls`、顺序或并发执行工具并将结果回填为 `tool` 消息，直到模型给出最终答复或触发终止条件。 |
| **核心工具集（Tools）** | 提供清晰的 JSON Schema 定义，至少覆盖：文件读取（建议带行号与范围切片）、代码搜索（grep/glob）、文件编辑/写入、Shell 命令执行（构建、跑单测、`git diff` 等）。 |
| **鲁棒性与容错机制** | 捕获非法 JSON 参数或未知工具名并回传清晰错误提示（让模型自纠而非程序崩溃）；支持工具执行超时、超长输出截断、API 网络错误重试与最大步数（Max Steps）保护。 |
| **任务执行与 Patch 导出** | 编写 `run_task.sh`：接收任务 ID 与 `problem_statement`，在隔离环境（Docker 容器或干净的 Git 工作区）运行 `madsLoop`，结束后导出标准 `git diff` 补丁与运行日志。 |
| **批量评测与指标统计** | 编写 `run_all.sh`：批量调度多道任务，汇总生成 `patches.json` 并运行评测，统一输出 Pass Rate、Total Tokens、Cost、Wall-clock Latency 与 Steps。 |
| **标准化日志追踪** | 支持 `--log` 参数，将完整运行轨迹按严格 Schema 写入 `madsLoop_logs/`，记录每一步的输入/输出、工具调用与 Token 消耗。 |
| **失败诊断与针对性迭代** | 分析基线运行的失败案例，修改 Harness（工具、Prompt、上下文或循环逻辑），将至少 **2 个原本失败的任务变为通过**，并整理不可解任务的证据。 |

### 2. 必须提交/产出的交付物（Deliverables）

对照 CS2680 官方目录规范，建议在 `assignment2/` 下组织如下产出：

```text
assignment2/
├── A2_STUDY_GUIDE.md          # 本学习指南
├── src/                       # madsLoop 核心源码
│   ├── agentic_loop.py        # 核心循环、状态管理、重试与终止控制
│   ├── tools.py               # 工具定义（JSON Schema）与本地执行器
│   └── prompts.py             # System Prompt 与任务模板
├── run_task.sh                # 单任务运行脚本（隔离执行 + 输出 Patch 与日志）
├── run_all.sh                 # 批量运行与评测脚本（汇总 patches.json 与指标）
├── madsLoop_logs/             # 符合标准 Schema 的 Agent 运行轨迹日志
├── solved_after_change.json   # 改进 Harness 后从失败变为成功的任务集合（至少 2 题）
├── unsolved.json              # 归因分析后的不可解/未解决任务集合
├── developer_logs/            # 开发过程中的辅助记录（如 Claude Code 会话 .jsonl）
└── writeup.md / writeup.pdf   # 总结报告（官方要求 1 页硬限制 PDF）
```

**Write-up 必须回答的 3 个核心问题**：
1. **不可解任务分析（Unsolvable Tasks）**：指出任务集中哪些题目本身不可解（与 Harness 无关），列出具体的 `instance_id`，并附上运行日志证据（Agent 尝试了什么、卡在哪里、为什么证明任务本身不可解）。
2. **相对基准设计的改动（Differences from Handout）**：用要点列出你在接口、工具、Prompt、上下文管理或循环逻辑上相比基础框架做了哪些改动，以及**为什么这么改**。
3. **从失败到通过的诊断闭环（Task Improvements）**：结合 `solved_after_change.json` 中的具体任务，说明你是如何从日志中定位根因、改动了哪部分 Harness 代码，最终让任务从失败转为通过的。

### 3. 推荐加分项（Extra Features）
- **与 A1 `Mads-Lens` 联动**：让 `madsLoop_logs/` 输出的格式兼容或可转换为 A1 的事件流格式，直接用自己做的可视化前端排查 A2 的失败轨迹。
- **横向对比实验**：在同一批任务上对比自研 `madsLoop` 与 Claude Code（或不同模型）的轨迹差异、步数分布与 Token 开销。
- **精细化编辑工具**：相比整文件覆写，提供基于上下文锚点或行号的精准 Patch/Replace 工具，并在匹配失败时返回附近行内容帮助模型修正。

---

## 三、 如何学习 A2？（4 步实操路线，建议周期 2 周）

### Step 1：先搭通“最小可运行”的 Agent Loop（第 1～3 天）

**不要一上来就做复杂优化或上下文压缩！** 先用纯 Python 写一个 200 行左右的最小闭环，能自己读代码、改文件、跑测试即可：

```text
User Problem Statement
         │
         ▼
  ┌─► 组装 messages + tools schema ──► 调用 LLM API (OpenAI-compatible)
  │                                            │
  │                                            ▼
  │                                  是否包含 tool_calls ?
  │                                   ├── 否 ──► 输出最终结果，结束循环
  │                                   └── 是
  │                                            │
  │                                            ▼
  └──── 回填 role="tool" 结果 ◄──── 本地执行工具（read / grep / edit / bash）
```

这一步重点完成：
1. **跑通 API 调用**：使用 `openai` Python SDK 连接兼容端点（`base_url` + `api_key` + `model`），确认 `tools` 参数和 `tool_calls` 返回格式解析无误。
2. **实现 4～5 个基础工具**：
   - `read_file(path, start_line, end_line)`：按行号范围读取，避免一次读几千行撑爆上下文。
   - `grep_search(pattern, path)` / `list_files(path)`：快速定位符号与目录结构。
   - `edit_file(path, old_str, new_str)`（或 `write_file`）：修改代码并返回明确的成功/失败信息。
   - `run_bash(command)`：运行 `pytest`、`git status`、`git diff` 等命令。
3. **手工跑通 1 个玩具任务**：在本地建一个小 Python 仓库，故意埋一个 Bug，看你的 `madsLoop` 能否自己找文件、跑测试、修 Bug、再验证通过。

---

### Step 2：补齐工程鲁棒性、上下文控制与标准日志（第 4～6 天）

把“玩具循环”升级为能扛住真实仓库任务的 Harness，重点解决 5 个工程痛点：

1. **畸形输出与工具报错兜底**：
   - 模型生成非法 JSON 参数、传错字段名、调用不存在的工具，或者 `edit_file` 的 `old_str` 匹配不到/匹配多处时，**绝不能抛出未捕获异常终止程序**，而要把清晰可操作的错误提示作为 `tool_result` 返回，让模型下一轮自我修正。
2. **输出截断与超时保护**：
   - `run_bash` 必须设置超时（如 30～60 秒），防止测试死锁或交互式命令卡死整个任务。
   - 对超长工具输出做截断（例如保留前 N 行 + 后 M 行，并注明省略了多少字符/行），避免单次 `pytest -vv` 或大文件读取瞬间打满上下文窗口。
3. **循环保护与 API 重试**：
   - 设置硬上限 `max_steps`（以及可选的 Token/费用预算上限）。
   - 检测连续重复调用完全相同参数的死循环，及时注入提示打断。
   - 对 API 限流（429）与临时网络波动（5xx）做指数退避重试。
4. **结构化轨迹落盘（`--log`）**：
   - 将每次运行的元数据（`instance_id`、模型名、起止时间）、每一步的请求/响应、工具入参/出参、Token 明细（`prompt_tokens` / `completion_tokens` / `cached_tokens`）按行写入 `madsLoop_logs/<task_id>.jsonl`。
   - 尽量保留与 A1 `Mads-Lens` 兼容的字段，方便直接用前端 UI 复盘长轨迹。

---

### Step 3：搭建自动化评测管道（`run_task.sh` & `run_all.sh`）（第 7～10 天）

没有评测集，Agent 调优就是“盲人摸象”。这一步把 `madsLoop` 接入可复现的评测环境：

1. **编写 `run_task.sh`**：
   - 读取单条任务配置（`instance_id`、`problem_statement`、仓库路径或镜像名）。
   - 在干净隔离环境（Docker 容器，或 `git worktree` / 重置到基准 Commit 的临时目录）中运行 `madsLoop`。
   - 运行结束后执行 `git diff` 导出补丁（Patch），保存轨迹日志并记录耗时。
2. **编写 `run_all.sh`**：
   - 遍历全部测试任务，依次（或受控并发）调用 `run_task.sh`。
   - 聚合所有补丁到 `patches.json`，运行自动化测试套件判定 Pass / Fail，并输出基线汇总表：

| 指标 | 说明 |
| :--- | :--- |
| **Pass Rate** | 通过单元测试验证的任务占比 |
| **Total / Avg Tokens** | 输入、输出及缓存命中 Token 统计 |
| **API Cost (USD)** | 单任务平均费用与总费用 |
| **Wall-clock Latency** | 单任务端到端耗时（拆分为 LLM 耗时 vs 工具执行耗时） |
| **Avg Steps** | 平均循环步数与触达 `max_steps` 的比例 |

> **自学环境适配建议（没有课程 Proxy 或 SWE-bench Pro 镜像怎么办？）**  
> 1. **模型替代**：使用任意支持 OpenAI-compatible Tool Calling 的 API（如 DeepSeek、Qwen、OpenAI、OpenRouter，或本地 Ollama/vLLM）。  
> 2. **评测集替代**：可直接拉取公开的 **SWE-bench Lite / Verified** 的 5～10 道轻量 Python 任务（配合 Docker），或者挑选 2～3 个开源小型 Python 仓库，手工构造 6～10 道真实任务（修 Bug、补单测、小型重构），每道题绑定确定的 `pytest` 验证脚本作为本地 Eval Set。关键在于**任务真实、验证全自动、基线可复现**。

---

### Step 4：逐条诊断失败日志、迭代 Harness 并写 Write-up（第 11～14 天）

这一步是 A2 最值钱的环节——**从“写完代码”进阶到“用数据驱动系统迭代”**：

1. **对 Baseline 失败任务做根因分类**：
   - **工具缺陷**：例如 `read_file` 没显示行号导致改错位置；`edit_file` 对缩进敏感反复失败；缺少好用的搜索工具导致 Agent 瞎猜路径。
   - **Prompt / 工作流缺陷**：Agent 读完需求直接盲改，改完不跑测试就宣布完成；或者遇到测试失败没有读报错堆栈就乱改。
   - **上下文与循环缺陷**：长日志刷屏导致遗忘最初需求；在同一个错误命令上反复重试耗尽 `max_steps`。
   - **任务本身不可解**：仓库缺少依赖、测试环境坏了、或问题描述与真实代码存在无法推断的歧义。
2. **做“小步快跑”的针对性改动**：
   - 每次只改 1～2 个明确假设（例如优化 `edit_file` 错误反馈、在 System Prompt 中强制“先复现再修改最后跑回归”、增加输出截断策略），重新跑 `run_all.sh` 验证前后变化。
   - 挑选至少 **2 道“基线失败 → 改动后通过”的任务**整理进 `solved_after_change.json`，保留改动前后的两份日志作为对比证据。
3. **撰写 `assignment2/writeup.md`（并可精简导出 1 页 `writeup.pdf`）**：
   - 用数据和日志片段说话，讲清楚：哪些题不可解、你偏离默认设计做了哪些关键改进、以及具体是如何把失败任务修通的。

---

## 四、 验收自检清单（Checklist）

- [ ] `madsLoop` 能脱离 Claude Code，独立调用 OpenAI 兼容 API 完成多轮 Tool-Use 循环
- [ ] 核心工具（读文件、搜索、编辑、Shell）具备清晰的 JSON Schema，且在参数错误、超时、超长输出时能优雅兜底不崩溃
- [ ] 具备 `max_steps`、防死循环与 API 重试机制，不会失控烧光额度或卡死
- [ ] 支持 `--log` 输出结构化 `.jsonl` 轨迹日志到 `madsLoop_logs/`，记录完整工具调用与 Token 统计
- [ ] `run_task.sh` 能在隔离环境中针对单任务生成干净的 `git diff` Patch
- [ ] `run_all.sh` 能批量跑完评测集，自动汇总 `patches.json` 并输出 Baseline 指标（Pass Rate / Tokens / Cost / Latency / Steps）
- [ ] 完成至少一轮基于日志分析的 Harness 迭代，产出 `solved_after_change.json`（至少 2 道从失败变通过的任务）与 `unsolved.json`
- [ ] 完成 `assignment2/writeup.md`（或 1 页 `writeup.pdf`），清晰回答不可解任务证据、相对基准的改动原因及失败修复过程

---

## 五、 在线参考资料

- **CS2680 官方课程主页**：[cs2680.seas.harvard.edu](https://cs2680.seas.harvard.edu/) / [cs2680.com](https://cs2680.com)
- **CS2680 官方阅读清单**：[Readings by Date](https://cs2680.seas.harvard.edu/readings/)
- **经典 Agent 循环范式**：[ReAct: Synergizing Reasoning and Acting in Language Models (arXiv:2210.03629)](https://arxiv.org/abs/2210.03629)
- **软件工程 Agent 评测基准**：[SWE-bench: Can Language Models Resolve Real-World GitHub Issues? (arXiv:2310.06770)](https://arxiv.org/abs/2310.06770)
- **Agent Harness 与工具工程实践**：[Anthropic Research: Building Effective Agents](https://www.anthropic.com/research/building-effective-agents)
- **工具协议参考**：[Model Context Protocol (MCP) 官方文档](https://modelcontextprotocol.io/)
