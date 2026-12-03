# A1 Step 2 详细实操指南：搭建后端桥接层（FastAPI + `uv`）

> 目标：把 `claude` CLI（`--output-format stream-json --verbose`）包装成一个标准本地 HTTP + SSE 服务，实现**实时流式推送、多轮 `--resume` 续接、安全中止进程、原始 `.jsonl` 轨迹落盘与历史回放**。

```text
Browser UI  <-- HTTP / SSE -->  FastAPI Backend  <-- stdin/stdout -->  claude CLI
                                      |
                                      v
                             sessions/<session_id>.jsonl
```

下面按 **6 个小步**手把手推进，每做完一步都可以立即验证。

---

## 1. 初始化项目与目录结构（使用 `uv`）

在 `assignment1/` 下初始化 Python 后端环境：

```bash
cd assignment1
uv init backend --no-readme
cd backend
uv add fastapi uvicorn pydantic
```

建议把后端拆成 3 个职责清晰的小文件（避免全堆在一个文件里）：

```text
assignment1/
├── backend/
│   ├── pyproject.toml
│   ├── main.py          # FastAPI 路由、CORS、SSE 流接口
│   ├── models.py        # Pydantic 请求/响应数据结构
│   └── runner.py        # 子进程管理、事件广播、取消任务、日志落盘
├── sessions/            # 自动生成的原始 .jsonl 会话归档目录
└── frontend/            # Step 3 要做的前端
```

---

## 2. 设计数据模型与运行时状态（`models.py` + `runner.py`）

先明确接口入参和内存中要维护的状态：

1. **请求模型（`models.py`）**：
   - `RunRequest`：
     - `prompt: str`（用户输入）
     - `cwd: str`（目标工作目录，后端需校验目录是否存在）
     - `session_id: str | None = None`（续接多轮对话时传入）
2. **运行时对象 `RunState`（`runner.py`）**：
   - `run_id: str`（如 `uuid.uuid4().hex[:12]`）
   - `status: Literal["running", "completed", "failed", "cancelled"]`
   - `session_id: str | None`（从 `system/init` 事件解析后回填）
   - `process: asyncio.subprocess.Process | None`（用于 `cancel` 终止子进程）
   - `events: list[dict]`（缓存本次运行已产生的所有事件）
   - `subscribers: list[asyncio.Queue]`（所有正在监听该次运行的 SSE 客户端队列）

> **为什么要用 `events` 列表 + `asyncio.Queue` 广播？**  
> 前端通常是先 `POST /api/runs` 拿到 `run_id`，再建立 `GET /api/runs/{run_id}/stream` 连接。这两步之间有几十毫秒时间差，如果直接把子进程输出管道给 SSE，早发出的 `init` 事件就会丢失。用“历史列表补发 + 队列实时推送”模式，即使前端晚连上或中途刷新页面，也不会丢事件。

---

## 3. 实现子进程驱动与流式解析（`runner.py` 核心）

按以下逻辑编写 `start_run()` 后台协程：

1. **拼装 CLI 命令**：
   ```python
   cmd = [
       "claude",
       "-p", req.prompt,
       "--output-format", "stream-json",
       "--verbose",
   ]
   if req.session_id:
       cmd.extend(["--resume", req.session_id])
   ```
   *(如果暂时用本地 Mock 回放脚本调试，把 `cmd` 换成 `["python", "mock_stream.py"]` 即可无缝切换。)*

2. **启动异步子进程（务必调大行缓冲限制！）**：
   ```python
   proc = await asyncio.create_subprocess_exec(
       *cmd,
       cwd=req.cwd,
       stdout=asyncio.subprocess.PIPE,
       stderr=asyncio.subprocess.PIPE,
       limit=10 * 1024 * 1024,  # 关键：设为 10MB，默认 64KB 读大文件 JSON 会报错
   )
   ```

3. **并发读取 `stdout` 和 `stderr`**（防止 `stderr` 写满缓冲区导致子进程死锁）：
   - **`read_stdout` 任务**：循环 `raw_line = await proc.stdout.readline()`，直到 `b""`（EOF）：
     - `line = raw_line.decode("utf-8", errors="replace").strip()`，空行跳过。
     - `json.loads(line)` 解析成 `event`（若某行不是合法 JSON，封装为 `{"type": "raw_stdout", "text": line}`，不要让后端崩溃）。
     - 若 `event.get("type") == "system"` 且含 `session_id`，记录 `run.session_id = event["session_id"]`。
     - 把 `event` 追加进 `run.events`，并广播给 `run.subscribers` 里的每个队列。
     - **实时落盘**：追加写入 `sessions/<session_id>.jsonl`（在拿到 `session_id` 之前可先暂存在内存缓冲区，拿到后一次性刷入文件，之后逐行追加并 `flush()`）。
   - **`read_stderr` 任务**：逐行读取 `proc.stderr`，若非空则封装成 `{"type": "stderr", "text": line}` 广播并记录，方便排查 CLI 报错。

4. **收尾与退出码处理**：
   - `await asyncio.gather(read_stdout(), read_stderr())`
   - `exit_code = await proc.wait()`
   - 根据退出状态更新 `run.status`：
     - 如果已被取消：`status = "cancelled"`
     - 如果 `exit_code == 0`：`status = "completed"`
     - 如果 `exit_code != 0`：`status = "failed"`，并广播一条自定义错误事件 `{"type": "run_error", "exit_code": exit_code, "message": "..."}`
   - 最后向所有订阅队列放入一个哨兵值 `None`（或 `{"type": "stream_end", "status": run.status}`），通知 SSE 端点正常关闭流。

5. **实现安全中止 `cancel_run(run_id)`**：
   - 先调用 `proc.terminate()`（发送 SIGTERM）；
   - 等待 3 秒（`asyncio.wait_for(proc.wait(), timeout=3)`），若仍未退出则调用 `proc.kill()`（强制 SIGKILL）。

---

## 4. 编写 FastAPI 路由与 SSE 接口（`main.py`）

1. **开启 CORS**：开发阶段前端通常跑在 `http://localhost:5173`（Vite），后端跑在 `http://localhost:8000`，需要在 FastAPI 中配置 `CORSMiddleware` 允许本地跨域。
2. **实现 5 个核心接口**：

| 接口 | 方法 | 作用与关键实现 |
| :--- | :---: | :--- |
| `/api/runs` | `POST` | 校验 `cwd` 存在 → 创建 `RunState` → 用 `asyncio.create_task(run_agent(...))` 异步启动 → 立即返回 `{"run_id": ...}`。 |
| `/api/runs/{run_id}/stream` | `GET` | 返回 `StreamingResponse(..., media_type="text/event-stream")`，设置响应头 `Cache-Control: no-cache`、`X-Accel-Buffering: no`。生成器里先遍历发送 `run.events` 已有历史，再 `await queue.get()` 逐条以 `f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"` 格式吐出，收到 `None` 时退出循环并在 `finally` 中移除订阅队列。 |
| `/api/runs/{run_id}/cancel` | `POST` | 调用 `cancel_run(run_id)` 终止子进程并返回最新状态。 |
| `/api/sessions` | `GET` | 扫描 `sessions/*.jsonl`，按修改时间倒序返回会话列表（含 `session_id`、首条用户 Prompt 摘要、更新时间、文件大小/事件条数）。 |
| `/api/sessions/{session_id}` | `GET` | 逐行读取 `sessions/{session_id}.jsonl` 并返回完整事件数组，供前端点击历史会话直接回放。 |

---

## 5. 用 `curl` 逐项验证后端（先测通再写前端）

1. **启动后端服务**：
   ```bash
   cd assignment1/backend
   uv run uvicorn main:app --reload --port 8000
   ```
2. **发起一次运行并拿到 `run_id`**：
   ```bash
   curl -s -X POST http://localhost:8000/api/runs \
     -H "Content-Type: application/json" \
     -d '{"prompt": "列出当前目录文件", "cwd": "/你的/测试/目录"}'
   ```
3. **监听 SSE 实时流**（注意加 `-N` 关闭 curl 输出缓冲）：
   ```bash
   curl -N http://localhost:8000/api/runs/<上一步拿到的run_id>/stream
   ```
   确认终端里能一条一条实时蹦出 `data: {...}`，而不是等任务全部跑完才一次性吐出。
4. **验证落盘与历史回放**：
   ```bash
   curl -s http://localhost:8000/api/sessions
   curl -s http://localhost:8000/api/sessions/<session_id>
   ```
5. **验证多轮续接与取消**：
   - 带上 `session_id` 再 `POST /api/runs` 问一个依赖上下文的问题，确认 Agent 记得上一轮内容。
   - 发起一个耗时任务（如“分析整个仓库”），中途调用 `POST /api/runs/<run_id>/cancel`，确认进程被干净杀掉且前端流收到结束信号。

---

## 6. 常见坑点排查

- **`asyncio.exceptions.LimitOverrunError`**：最常见的坑！Python `StreamReader` 默认单行上限 64KB，工具读取大文件时单行 JSON 会超限，务必在 `create_subprocess_exec` 中传入 `limit=10 * 1024 * 1024`。
- **SSE 不实时、卡到最后一起输出**：检查三处——① 后端是否逐行 `readline()` 而非 `communicate()`；② SSE 响应是否带 `Cache-Control: no-cache` 与 `X-Accel-Buffering: no`；③ `curl` 测试是否加了 `-N`。
- **子进程卡住无输出**：确认 CLI 在无头模式下没有等待终端交互确认（例如权限弹窗）；测试阶段可先用只读任务验证，或按需配置 CLI 允许的工具权限参数。
- **连接断开后内存泄漏**：SSE 客户端关闭浏览器标签页时，FastAPI 生成器会收到取消异常，务必在 `try ... finally` 里把对应 `queue` 从 `run.subscribers` 中移除。
