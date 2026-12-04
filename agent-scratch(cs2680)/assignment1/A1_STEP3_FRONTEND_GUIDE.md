# A1 Step 3 详细实操指南：搭建 React 前端观测台（Mads-Lens UI）

> 技术栈：**React + TypeScript + Vite + Tailwind CSS**  
> 目标：把 Step 2 后端推送的线性 `stream-json`（SSE）事件流，实时渲染成**可读、可折叠、支持 Subagent 嵌套树、多轮续接、实时成本统计与历史回放**的观测界面。

---

## 页面布局预览

动手前先对最终界面有一个整体画面感：

```text
+------------------------------------------------------------------------------+
| [状态: Running]  Session: 0928dce7...  耗时: 8.1s  Token: 109k (Cache 95%) $0.68 |
+--------------------+---------------------------------------------------------+
| [+ 新建会话]       |                                                         |
|                    |  [User] 帮我分析这个项目的结构并找出核心入口               |
| 历史会话 (Sessions) |                                                         |
| • 0928dce7 ($0.68) |  [Thinking ▼] 思考过程（默认折叠，点击展开）              |
| • 4f1a92bc ($0.12) |                                                         |
|                    |  [Tool: Glob ✅] pattern: "**/*"   [展开输出 ▼]          |
| ------------------ |                                                         |
| 调用大纲 (Outline)  |  [Subagent: Explore ✅] 探索后端结构  [展开子轨迹 ▼]     |
| 1. Glob            |    ├─ [Tool: Read ✅] backend/main.py                   |
| 2. Task (Explore)  |    └─ [Tool: Read ✅] backend/runner.py                 |
| 3. Read            |                                                         |
|                    |  [Assistant] 这个项目的核心入口位于 backend/main.py ...  |
|                    +---------------------------------------------------------+
|                    | 工作目录 (cwd): /Users/.../assignment1                  |
|                    | [ 输入 Prompt（续接当前会话 0928dce7...） ] [发送 / 停止] |
+--------------------+---------------------------------------------------------+
```

下面按 **7 个小步**循序渐进实现。

---

## 3.1 初始化 React + TypeScript + Tailwind 项目

先确认本机已安装 Node.js（建议 v18+）：

```bash
node -v
npm -v
```

在 `assignment1/` 目录下用 Vite 创建前端项目（如果之前建过空的 `frontend/` 文件夹，可以先删掉或直接进入初始化）：

```bash
cd assignment1
rm -rf frontend
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install
```

安装 3 个最实用的轻量依赖：
- `tailwindcss` + `@tailwindcss/vite`：原子化 CSS，写样式极快
- `lucide-react`：干净美观的图标库（加载动画、折叠箭头、终端/文件图标）
- `react-markdown`：把 Agent 回复的 Markdown 文本渲染漂亮

```bash
npm install tailwindcss @tailwindcss/vite lucide-react react-markdown
```

### 配置 `vite.config.ts`（关键：配置 `/api` 代理）

打开 `frontend/vite.config.ts`，配置 Tailwind 插件以及开发代理——这样前端直接请求 `/api/runs`，Vite 会自动转发给 `http://127.0.0.1:8000`：

```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
```

在 `frontend/src/index.css` 顶部清空默认样式，只保留一行启用 Tailwind：

```css
@import "tailwindcss";
```

### 推荐目录结构

```text
assignment1/frontend/src/
├── main.tsx                 # React 挂载入口（Vite 默认生成）
├── index.css                # Tailwind 入口
├── types.ts                 # 所有事件与视图数据的 TypeScript 类型定义
├── api.ts                   # 封装后端 HTTP + SSE（EventSource）调用
├── parser.ts                # 【核心】纯函数：把原始事件数组归并成轨迹树 + 指标
├── App.tsx                  # 主页面状态管理与布局拼接
└── components/
    ├── MetricsBar.tsx       # 顶部状态与 Token/费用监控条
    ├── Sidebar.tsx          # 左侧历史会话列表 + 调用大纲
    ├── Timeline.tsx         # 主时间线（思考、文本、工具、错误）
    ├── ToolCallCard.tsx     # 工具卡片（含折叠输出 & 递归渲染 Subagent 子树）
    └── PromptInput.tsx      # 底部目录设置、Prompt 输入与发送/停止按钮
```

---

## 3.2 定义类型与封装 API 客户端（`src/types.ts` + `src/api.ts`）

### 1. `src/types.ts`：对齐后端与 `sample_trace.jsonl`

根据你在 Step 1 抓到的真实 `sample_trace.jsonl`，定义清晰的类型：

- **原始事件（`RawEvent`）**：
  - `user_prompt`：后端注入的用户提问（`prompt`、`cwd`、`timestamp`）
  - `system`（`subtype: "init"`）：包含 `session_id`、`model`、`cwd`、`tools`
  - `assistant`：包含 `parent_tool_use_id`（`null` 表示主 Agent，非空表示属于某个 Subagent）以及 `message.content[]`（块类型为 `thinking` / `text` / `tool_use`）
  - `user`：包含 `parent_tool_use_id` 和 `message.content[]`（块类型为 `tool_result`，带 `tool_use_id`、`content`、`is_error`）
  - `result`：包含 `duration_ms`、`total_cost_usd`、`num_turns`、`usage`（`input_tokens`、`output_tokens`、`cache_read_input_tokens`、`cache_creation_input_tokens`）
  - `stderr` / `run_error` / `stream_end`：后端补充的运行状态与错误事件
- **归并后的视图节点（`TimelineItem`）**：
  - `user_prompt` 节点
  - `thinking` 节点
  - `text` 节点
  - `tool_call` 节点（含 `id`、`name`、`input`、`result`、`isError`、`status: "running" | "success" | "error"`、`children: TimelineItem[]` —— **这个 `children` 就是 Subagent 嵌套树的关键！**）
  - `error` 节点（用于展示 `stderr` 和 `run_error`）

### 2. `src/api.ts`：封装 5 个后端调用

对应 Step 2 后端的接口：
1. `createRun(req)`：`fetch("/api/runs", { method: "POST", ... })` → 返回 `{ run_id, status, session_id }`
2. `subscribeRunStream(runId, onEvent, onError)`：
   - 使用浏览器原生 `new EventSource(\`/api/runs/${runId}/stream\`)`
   - 在 `es.onmessage` 里 `JSON.parse(e.data)` 并回调 `onEvent(evt)`
   - **关键**：收到 `evt.type === "stream_end"` 时，立刻调用 `es.close()`，防止流正常结束后浏览器自动重连！
   - 返回一个关闭函数 `() => es.close()` 供组件卸载或手动取消时清理。
3. `cancelRun(runId)`：`POST /api/runs/${runId}/cancel`
4. `fetchSessions()`：`GET /api/sessions`
5. `fetchSessionEvents(sessionId)`：`GET /api/sessions/${sessionId}`

---

## 3.3 核心大脑：编写纯函数“事件归并器”（`src/parser.ts`）

> **设计原则（非常重要）**：不要在收到每条 SSE 事件时去手动改一堆零散的 React State！  
> 正确做法是：**React 里只存一份原始数组 `events: RawEvent[]`**，然后写一个纯函数 `parseEvents(events)`，每次 `events` 更新时自动重新计算整棵树和所有统计指标。这样做既支持**实时流式渲染**，又天然支持**历史 `.jsonl` 离线回放**，两套场景共用 100% 同一份逻辑！

`parseEvents(events)` 的核心归并步骤如下：

1. **初始化容器**：
   - `rootItems: TimelineItem[] = []`（主 Agent 时间线）
   - `toolCallMap = new Map<string, ToolCallItem>()`（按 `tool_use.id` 索引所有工具卡片）
   - `metrics`（累加所有 Token、费用、耗时、轮次）
   - `sessionId`、`model`、`cwd`
2. **定义一个小工具函数 `appendItem(item, parentToolUseId)`**：
   - 如果 `parentToolUseId` 不为空，且 `toolCallMap.has(parentToolUseId)`：  
     → 把 `item` 追加到 `toolCallMap.get(parentToolUseId)!.children` 里（**自动形成 Subagent 嵌套树**）！
   - 否则：  
     → 追加到主时间线 `rootItems` 里。
3. **顺序遍历 `events`**：
   - `type === "user_prompt"` → 放入 `rootItems`
   - `type === "system"` & `subtype === "init"` → 记录 `sessionId`、`model`、`cwd`
   - `type === "assistant"` → 遍历 `event.message.content` 中的每个内容块：
     - `block.type === "thinking"` → 调用 `appendItem({ kind: "thinking", text: block.thinking }, parentId)`
     - `block.type === "text"` → 调用 `appendItem({ kind: "text", text: block.text }, parentId)`
     - `block.type === "tool_use"` → 创建一个 `ToolCallItem`（初始 `status: "running"`、`children: []`），存入 `toolCallMap.set(block.id, card)`，再调用 `appendItem(card, parentId)`
   - `type === "user"` → 遍历 `event.message.content` 中的 `tool_result` 块：
     - 用 `block.tool_use_id` 去 `toolCallMap` 查出对应的 `card`
     - 填入 `card.result`（兼容字符串或内容块数组），设置 `card.isError = Boolean(block.is_error)`，更新 `card.status = card.isError ? "error" : "success"`
   - `type === "result"` → 累加/更新 `durationMs`、`totalCostUsd`、`turns` 及 `usage` 里的 4 类 Token（`input`、`output`、`cache_read`、`cache_creation`）
   - `type === "stderr"` 或 `"run_error"` → 放入错误节点，高亮提醒用户
4. **生成大纲（`outline`）**：
   - 扫描 `rootItems`，把其中的 `user_prompt` 和 `tool_call`（尤其是派生了 Subagent 的 `Task` / `Agent` 卡片）提取为大纲条目，供左侧栏点击平滑滚动定位。

---

## 3.4 拆分并实现 5 个核心 UI 组件（`src/components/`）

按“从简单到核心”的顺序逐个实现：

### 1. `MetricsBar.tsx`（顶部监控条）
- 左侧：显示当前状态徽章（`Idle` 灰色 / `Running` 蓝色带旋转动画 / `Completed` 绿色 / `Failed` 红色 / `Cancelled` 黄色）、模型名、以及可一键复制的短 `session_id`。
- 右侧：实时展示 4 组关键指标：
  - **耗时**：如 `8.1s`
  - **Input / Output Token**：如 `In: 109.3k / Out: 78`
  - **Cache 命中**：`Read` vs `Creation`，并顺手算出命中率百分比（例如 `Cache Read / (Input + Cache Read + Cache Creation)`）
  - **总费用**：如 `$0.6852`

### 2. `ToolCallCard.tsx`（工具卡片 + 递归 Subagent 树）
这是 A1 最出彩的组件，包含 3 个区块：
- **卡片头部**（点击可展开/折叠）：
  - 状态图标（运行中转圈 / 成功绿勾 / 失败红叉）
  - 工具名称标签（如 `Read`、`Bash`、`Edit`、`Task`）
  - 一行简短入参摘要（例如 `Read` 显示文件路径，`Bash` 显示命令，`Task` 显示子任务描述）
  - 如果 `card.children.length > 0`，显示一个醒目的 **Subagent 徽章**（例如 `Subagent · 5 steps`）
- **展开后的详情区**：
  - `Input`：格式化后的 JSON 参数
  - `Output`：工具返回结果（限制最大高度 `max-h-80 overflow-y-auto` 防止刷屏；若 `isError` 为真则用红色边框与浅红背景高亮）
- **递归嵌套子轨迹区**：
  - 当 `card.children.length > 0` 时，在卡片下方用**左侧缩进竖线（`border-l-2 pl-4`）**递归渲染子节点列表（子节点里如果有嵌套的 `ToolCallCard` 也能继续递归展开/折叠）。

### 3. `Timeline.tsx`（主时间线）
遍历 `rootItems`，按 `kind` 分发渲染：
- `user_prompt`：右对齐或带明显边框的用户提问卡片
- `thinking`：浅灰/淡紫色的可折叠区块（默认折叠，标明“思考过程”，点击展开看模型内心独白）
- `text`：用 `react-markdown` 渲染 Agent 的最终回复和解释
- `tool_call`：交给 `<ToolCallCard />`
- `error`：红色警告卡片，完整展示 `stderr` 或进程退出码

### 4. `Sidebar.tsx`（左侧导航栏）
- 顶部：`+ 新建会话` 按钮（清空当前 `events` 和 `sessionId`，准备开启全新对话）。
- 上半区 **历史会话列表**：展示 `GET /api/sessions` 返回的记录（首条提问摘要、事件条数、费用），点击任意一条即可加载回放。
- 下半区 **当前调用大纲（Outline）**：列出当前轨迹中的所有工具调用与 Subagent，点击自动滚动到对应卡片（`document.getElementById(item.id)?.scrollIntoView({ behavior: "smooth" })`）。

### 5. `PromptInput.tsx`（底部控制栏）
- 一行 `cwd`（工作目录）输入框，默认填入你常用的测试目录，并记住到 `localStorage`。
- 多行 Prompt 输入框（支持 `Cmd/Ctrl + Enter` 快捷发送）。
- 发送按钮旁边清晰标出当前模式：**“开启新会话”** 还是 **“续接会话 `0928dce7...`”**。
- 当 `status === "running"` 时，切换显示红色的 **“停止运行”** 按钮（调用 `cancelRun(activeRunId)`）。

---

## 3.5 在 `App.tsx` 中串联全流程

`App.tsx` 只需要维护极少的几个核心 State：

```ts
const [events, setEvents] = useState<RawEvent[]>([]);
const [sessions, setSessions] = useState<SessionSummary[]>([]);
const [activeRunId, setActiveRunId] = useState<string | null>(null);
const [status, setStatus] = useState<"idle" | "running" | "completed" | "failed" | "cancelled">("idle");
const [sessionId, setSessionId] = useState<string | null>(null);
const [cwd, setCwd] = useState<string>("/Users/mars/Documents/code/project_code/easy-agent/agent-scratch(cs2680)/assignment1");
```

用 `useMemo` 派生整棵视图树（核心优雅写法）：

```ts
const trace = useMemo(() => parseEvents(events), [events]);
```

串联 3 条主交互链：
1. **首次进入页面（`useEffect`）**：调用 `fetchSessions()` 拉取左侧历史列表。
2. **发送 Prompt（`handleSend`）**：
   - 如果是全新会话，清空 `events`；如果是续接会话（`sessionId` 非空），保留已有 `events`，新事件直接接着往后追加。
   - 调用 `createRun({ prompt, cwd, session_id: sessionId })` 拿到 `run_id`。
   - 调用 `subscribeRunStream(run_id, onEvent)`：
     - 每收到一条事件就 `setEvents(prev => [...prev, evt])`。
     - 若事件含 `session_id`，更新 `setSessionId(evt.session_id)`。
     - 收到 `stream_end` 时更新最终 `status`、清空 `activeRunId`、重新调用 `fetchSessions()` 刷新左侧列表。
3. **点击左侧历史会话（`handleSelectSession`）**：
   - 关闭当前可能存在的 SSE 连接。
   - 调用 `fetchSessionEvents(id)`，把返回的事件数组直接 `setEvents(data.events)`，同时 `setSessionId(id)` —— 此时你既可以**离线回放完整轨迹**，又可以在底部输入框里**直接续接这个历史会话继续追问**！

---

## 3.6 前后端联调与 5 项验收测试

同时打开两个终端：

```bash
# 终端 1：启动 FastAPI 后端（端口 8000）
cd assignment1/backend
uv run uvicorn main:app --reload --port 8000

# 终端 2：启动 Vite 前端（端口 5173）
cd assignment1/frontend
npm run dev
```

浏览器打开 **http://localhost:5173**，按顺序测通下面 5 个场景：

1. **基础流式对话**：输入 `"简单介绍当前目录"`，确认思考块、回复文本能实时蹦出来，顶部实时显示耗时、Token 和费用。
2. **工具卡片配对与折叠**：输入 `"读取 backend/main.py 并总结有哪些接口"`，确认 `Read` 卡片先显示运行中、完成后变为绿色，长文件内容默认折叠可展开。
3. **Subagent 嵌套树**：输入一个需要派发子代理的任务（如 `"使用 Explore 子代理帮我全面梳理这个仓库的架构"`），确认子代理内部的多次 `Read`/`Glob` 正确嵌套在父卡片下，可以一键折叠。
4. **多轮续接（`--resume`）**：不点新建会话，直接追问 `"把刚才的总结精简成 3 条要点"`，确认上下文保持连贯且新轨迹顺滑接在后面。
5. **中止与历史回放**：
   - 发一个耗时任务，中途点 **停止**，确认状态变为 `Cancelled` 且后端进程已退出。
   - 刷新浏览器，点击左侧历史会话，确认完整轨迹和费用统计无损回放。

---

## 3.7 React 初学者高频避坑清单

- **绝对不要直接修改 state 数组**：往事件列表加数据时，必须写 `setEvents(prev => [...prev, evt])`，不要写 `events.push(evt)`，否则 React 不会触发重新渲染。
- **收到 `stream_end` 必须关闭 `EventSource`**：浏览器原生 `EventSource` 在服务端断开连接后默认会自动重连，如果不调用 `es.close()`，任务结束后浏览器会反复重连 `/stream`。
- **长轨迹自动滚动的体验**：可以在时间线底部放一个空的 `<div ref={bottomRef} />`，新事件到来时平滑滚动；进阶优化是判断用户是否手动往上翻了（离底部超过 100px 时暂停自动滚到底部）。
- **善用 Step 1 的 `sample_trace.jsonl` 调试 UI**：可以先把它复制到 `assignment1/sessions/sample_trace.jsonl`，前端点左侧会话就能零费用反复调试界面样式！
