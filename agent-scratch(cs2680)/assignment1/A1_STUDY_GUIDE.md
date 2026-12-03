# CS2680 Assignment 1 (`Mads-Lens`) 专项学习与实战指南

> 主题：**Mads-Lens: Watch the agent work**  
> 定位：为现代 Coding Agent（课程默认 **Claude Code**）打造一个浏览器端实时观测与交互前端。

---

## 一、 A1 的目标是什么？

A1 表面上是做一个 Web UI，但它在整门 CS2680 课程里的真正目标不是“考前端开发”，而是**在自己从零写 Agent（A2）之前，先彻底透视一个工业级 Coding Agent 是如何运转的**。

完成 A1 后，你应该达到以下 **5 个核心目标**：

1. **看清 Agent 的事件流协议**：理解一个 Coding Agent 从初始化、思考、调用工具、接收结果到结束汇总的完整消息生命周期。
2. **建立可观测性思维（Observability）**：学会把黑盒的 CLI 输出转化为结构化轨迹（Trace），做到“每一步都可查、可回放、可度量”。
3. **理解 Subagent 与多轮会话机制**：搞清楚主 Agent 如何派生子代理、子代理如何隔离/汇总上下文，以及多轮对话如何通过 `session_id` 续接。
4. **建立 Token 与成本直觉**：亲眼看到一次真实编程任务中，Input / Output / Cache Read / Cache Write 各占多少、钱和时间分别花在哪个环节。
5. **沉淀 A2 / A3 的设计输入**：通过观察 Claude Code 的行为模式（以及它卡壳、重试、上下文膨胀的瞬间），为接下来自己写 Agent Loop（A2）和做 Token 优化（A3）积累第一手数据。

---

## 二、 我需要完成什么？（任务与交付物）

### 1. 核心功能需求（Baseline）

| 模块 | 需要实现的能力 |
| :--- | :--- |
| **CLI 驱动与流式解析** | 以无头模式启动 `claude -p ... --output-format stream-json --verbose`，按行实时解析 NDJSON 事件流。 |
| **交互入口** | 浏览器界面支持输入 Prompt、选择/指定目标工作目录（`cwd`），并支持运行中状态显示与手动中止。 |
| **实时轨迹流** | 通过 SSE 或 WebSocket 将事件实时推送到前端，区分展示系统初始化、模型思考/文本、工具调用与最终汇总。 |
| **工具调用卡片** | 将 `tool_use` 与对应的 `tool_result` 按调用 ID 配对展示；长输出（如大文件、`bash` 日志）默认折叠，错误状态高亮。 |
| **Subagent 树状视图** | 当主 Agent 派生子代理时，能清晰展示层级关系（嵌套在派生调用下、可展开/折叠，或提供侧边调用大纲），避免主时间线刷屏。 |
| **多轮会话续接** | 自动记录 `session_id`，在同一会话中继续提问时自动拼接 `--resume <session_id>`，保持上下文连续。 |
| **状态与成本监控** | 实时统计并展示单轮及累计的 Token 明细（Input / Output / Cache）、花费金额（USD）与执行时长；清晰呈现运行失败信息。 |
| **轨迹落盘与回放** | 将每次运行的原始 `.jsonl` 轨迹归档到本地，支持随时重新打开历史会话复盘。 |

### 2. 必须提交的交付物（Deliverables）

- `assignment1/` 下的完整可运行代码（后端桥接服务 + 前端 UI + `README.md` 启动说明）。
- 若干次真实运行的原始会话归档（如 `sessions/*.jsonl`）。
- `assignment1/writeup.md`：
  - 系统架构与核心设计说明
  - 关键界面截图（正常执行流、工具卡片、Subagent 嵌套、成本面板、报错处理等）
  - 超出基础要求的亮点特性说明
  - **推荐补充**：用自己做的 Mads-Lens 观察 2～3 个真实编程任务后的《系统观察笔记》

### 3. 推荐加分项（Extra Features）
- **历史轨迹离线回放器**：不消耗 API 费用，直接加载本地 `.jsonl` 文件按时间线回放。
- **Token 分布可视化**：按轮次画出上下文增长曲线，或按工具类型统计 Token 占比。
- **Diff / 代码高亮**：针对文件编辑类工具（如 `Edit` / `Write`）渲染彩色 Diff 视图。
- **搜索与过滤**：支持按工具名、报错状态或关键字快速筛选长轨迹。

---

## 三、 如何学习 A1？（4 步实操路线）

### Step 1：先在终端把 `stream-json` 协议摸透（第 1～2 天）

**不要一上来就写网页！** 先在终端里把原始事件流抓下来逐行看懂：

```bash
claude -p "查看当前目录结构，并解释每个文件的作用" \
  --output-format stream-json --verbose | tee sample_trace.jsonl
```

重点研究 `sample_trace.jsonl` 中的 **4 类核心事件**：
1. **`system`（`init`）**：提取 `session_id`、模型名、可用工具列表、工作目录。
2. **`assistant`**：观察内容块（`text`、`thinking`、`tool_use` 中的 `id` / `name` / `input`）。
3. **`user`（tool result）**：观察如何通过 `tool_use_id` 与上一步的 `tool_use` 配对，以及工具报错时的字段结构。
4. **`result`**：提取总耗时、费用（`total_cost_usd`）和 Token 统计（含 Prompt Cache 读写命中）。

随后验证**多轮续接**：
```bash
claude -p "把刚才的说明整理成一个简短的总结" \
  --resume <从上面日志拿到的session_id> \
  --output-format stream-json --verbose
```

> **如果没有 Claude Code 环境怎么办？**  
> 可以先用支持流式 JSON 输出的其他 Coding CLI，或者手写/采集一份标准 NDJSON 样本文件，做一个“模拟流式回放脚本”逐行输出，先把后端解析和前端可视化全部跑通，再无缝切换到真实 CLI。

---

### Step 2：搭建后端桥接层（第 3～4 天）

使用 **Python（FastAPI）** 或 **Node.js（Express / Hono）** 写一个轻量的本地服务，负责把 CLI 包装成 Web API：

```text
Browser UI  <-- SSE / WebSocket -->  Local Backend  <-- stdin/stdout -->  claude CLI
                                           |
                                           v
                                  sessions/<id>.jsonl
```

重点关注 4 个工程细节：
1. **流式转发**：子进程按行读取 `stdout`（避免整块缓冲导致前端卡顿），每读到一行 JSON 立刻通过 SSE/WebSocket 推送。
2. **错误与退出处理**：同时监听 `stderr` 和子进程退出码（exit code），非 0 退出时给前端推明确的错误事件；提供接口支持用户点击“停止”时安全终止子进程。
3. **原始日志落盘**：原封不动把每一行 JSON 追加写入 `sessions/<session_id>.jsonl`，便于历史查看和后续分析。
4. **接口设计（参考）**：
   - `POST /api/runs`：传入 `{ prompt, cwd, session_id? }`，启动运行并返回 `run_id`
   - `GET /api/runs/{run_id}/stream`：SSE 实时推送事件流
   - `POST /api/runs/{run_id}/cancel`：中止正在运行的子进程
   - `GET /api/sessions` & `GET /api/sessions/{session_id}`：列出和回放历史轨迹

---

### Step 3：实现前端状态机与可视化（第 5～8 天）

前端技术栈随意（React / Vite / Vue / 原生 HTML+JS 均可），核心难点不在样式，而在**把线性 NDJSON 事件流还原为结构化的执行树**：

1. **事件归并层（建议单独写一个纯函数/Store）**：
   - 维护 `toolCallMap[tool_use_id]`：收到 `tool_use` 时创建卡片（状态为 `running`），收到匹配的 `tool_result` 时填入结果并更新状态为 `success` / `error`。
   - 维护 **Subagent 树关系**：识别派生子代理的调用节点（如 `parent_tool_use_id` 或对应的子代理工具调用），把子代理内部事件归属到父节点之下，形成可折叠的子树。
   - 维护 **累计指标**：每收到带 `usage` 或 `result` 的事件，实时累加 Input / Output / Cache Read / Cache Write Token 和费用。
2. **界面布局建议**：
   - **左侧栏**：历史会话列表 + 当前会话的调用大纲（Outline，方便长轨迹跳转）。
   - **主视图**：时间线轨迹流（思考块、工具卡片、嵌套 Subagent 区块）+ 底部输入框（支持选目录、自动续接当前 `session_id`）。
   - **顶部状态条**：当前运行状态（Idle / Running / Failed）、当前 `session_id`、累计耗时、Token 明细与费用。

---

### Step 4：实测观察并撰写 `writeup.md`（第 9～10 天）

用你刚建好的 **Mads-Lens** 跑 2～3 个真实开发任务（例如：让 Agent 阅读一个小项目、修一个 Bug、写一组单元测试），结合界面数据在 `assignment1/writeup.md` 里回答以下问题：

1. **Token 都去哪了？** System Prompt、工具输出、多轮累积历史各占多少比例？
2. **缓存效率如何？** Prompt Cache 命中率高吗？哪些操作会导致缓存失效？
3. **耗时瓶颈在哪？** 是模型思考慢，还是某个工具执行慢，还是串行轮次太多？
4. **失败模式有哪些？** Agent 在什么场景下会反复重试、读错文件或陷入低效循环？

---

## 四、 验收自检清单（Checklist）

- [ ] 能在终端熟练运行 `claude -p ... --output-format stream-json --verbose` 并看懂全部核心事件字段
- [ ] 能通过 Web UI 选择工作目录、输入 Prompt 并实时看到流式输出
- [ ] `tool_use` 与 `tool_result` 正确配对，超长输出可折叠，失败有清晰提示
- [ ] 触发 Subagent 时能够层级嵌套展示，不会与主流程混作一团
- [ ] 支持同一会话多轮追问（`--resume`）且上下文保持一致
- [ ] 界面实时显示耗时、Token 明细与费用统计
- [ ] 原始 `.jsonl` 轨迹已持久化，支持历史查看或回放
- [ ] 完成 `assignment1/writeup.md`（含架构说明、截图与实测观察笔记）

---

## 五、 在线参考资料

- **CS2680 官方课程主页**：[cs2680.seas.harvard.edu](https://cs2680.seas.harvard.edu/)
- **CS2680 官方阅读清单**：[Readings by Date](https://cs2680.seas.harvard.edu/readings/)
- **Claude Code 无头模式与 `stream-json` 文档**：[Run Claude Code Programmatically](https://code.claude.com/docs/en/headless)
- **Agent 设计参考**：[Anthropic Research: Building Effective Agents](https://www.anthropic.com/research/building-effective-agents)
- **工具协议参考**：[Model Context Protocol (MCP) 官方文档](https://modelcontextprotocol.io/)
