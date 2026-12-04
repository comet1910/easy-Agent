"""Mads-Lens 后端入口：FastAPI HTTP 路由与 SSE 实时事件流。

【启动方式】
在 assignment1/backend/ 目录下执行：
    uv run uvicorn main:app --reload --port 8000

启动后：
- 后端地址：http://localhost:8000
- 自动生成的接口调试页面：http://localhost:8000/docs
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from models import RunRequest, RunResponse, SessionSummary
from runner import RUNS, cancel_run, list_sessions, load_session_events, start_run

# 创建 FastAPI 应用实例，uvicorn main:app 中的 `app` 指的就是这个变量
app = FastAPI(title="Mads-Lens Backend", version="0.1.0")

# 【为什么需要配置 CORS？】
# 开发时前端页面通常运行在 http://localhost:5173（Vite），而后端在 http://localhost:8000。
# 浏览器出于安全策略（同源策略）默认会拦截不同端口之间的请求；
# 加上 CORSMiddleware 后，浏览器就会放行本地前端发过来的 HTTP 和 SSE 请求。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # 本地开发阶段允许任意来源，生产环境应改为具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict[str, str]:
    """健康检查接口：用来快速确认后端服务是否正常存活。"""
    return {"status": "ok"}


@app.post("/api/runs", response_model=RunResponse)
async def create_run(req: RunRequest) -> RunResponse:
    """发起一次新的 Agent 运行。

    工作流程：
    1. 校验前端传入的工作目录（cwd）在本地是否真实存在；
    2. 调用 start_run(req) 在后台异步启动 claude 子进程；
    3. 立刻返回 run_id，前端拿到后再去连接 GET /api/runs/{run_id}/stream 收实时数据。
    """
    # expanduser() 支持路径里带 `~`（例如 ~/Documents/...）
    cwd_path = Path(req.cwd).expanduser()
    if not cwd_path.exists() or not cwd_path.is_dir():
        raise HTTPException(status_code=400, detail=f"目标工作目录不存在: {req.cwd}")

    # 统一转为绝对路径后再传给子进程
    req.cwd = str(cwd_path.resolve())
    run = start_run(req)
    return RunResponse(run_id=run.run_id, status=run.status, session_id=run.session_id)


@app.get("/api/runs/{run_id}/stream")
async def stream_run(run_id: str) -> StreamingResponse:
    """通过 SSE（Server-Sent Events）实时推送指定 run 的事件流。

    【什么是 SSE？】
    SSE 是基于普通 HTTP 的单向长连接协议，后端可以源源不断地向浏览器“吐”数据，
    每条消息固定格式为：
        data: <JSON字符串>\n\n
    （注意末尾必须是两个换行符 `\n\n`，浏览器原生 EventSource 才能识别为一条完整消息）
    """
    run = RUNS.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"找不到 run_id: {run_id}")

    async def event_generator() -> AsyncGenerator[str, None]:
        # 为当前这一个浏览器连接创建专属队列
        queue: asyncio.Queue[dict | None] = asyncio.Queue()

        # 【防丢事件/防重复的小技巧】
        # 在单线程 asyncio 中，下面两行之间没有 await，因此不会发生协程切换：
        # - snapshot 拍下了“连接这一瞬间之前”的所有历史事件；
        # - queue 只会收到“连接这一瞬间之后”的新事件；
        # 两者无缝衔接，既不会丢掉早发出的 init 事件，也不会重复发同一条事件。
        run.subscribers.append(queue)
        snapshot = list(run.events)

        try:
            # 第 1 步：先把连接之前已经产生的历史事件补发给前端
            for evt in snapshot:
                yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"

            # 如果连上来时任务早就跑完了（例如历史 run），补发完直接结束连接
            if run.status != "running":
                return

            # 第 2 步：进入实时等待循环，子进程每产出一条新事件就立刻 yield 推给前端
            while True:
                evt = await queue.get()
                if evt is None:  # 收到 runner.py 发出的 None 结束哨兵，跳出循环关闭连接
                    break
                yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"
        finally:
            # 无论正常结束，还是用户中途关掉浏览器标签页导致连接中断，
            # 都必须把当前队列从订阅者列表里移除，否则会造成内存泄漏。
            if queue in run.subscribers:
                run.subscribers.remove(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",  # 禁止浏览器或代理缓存 SSE 流
            "Connection": "keep-alive",   # 保持长连接
            "X-Accel-Buffering": "no",    # 禁用反向代理（如 Nginx）缓冲，确保逐条实时送达
        },
    )


@app.post("/api/runs/{run_id}/cancel", response_model=RunResponse)
async def stop_run(run_id: str) -> RunResponse:
    """手动中止正在运行的 Agent 子进程（对应前端的“停止”按钮）。"""
    run = await cancel_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"找不到 run_id: {run_id}")
    return RunResponse(run_id=run.run_id, status=run.status, session_id=run.session_id)


@app.get("/api/sessions", response_model=list[SessionSummary])
async def get_sessions() -> list[SessionSummary]:
    """列出 sessions/ 目录下所有已落盘的历史会话摘要（用于前端左侧历史栏）。"""
    return list_sessions()


@app.get("/api/sessions/{session_id}")
async def get_session_detail(session_id: str) -> dict:
    """读取某个历史会话的完整事件数组（点击左侧历史会话时用于离线回放）。"""
    events = load_session_events(session_id)
    if events is None:
        raise HTTPException(status_code=404, detail=f"找不到会话: {session_id}")
    return {"session_id": session_id, "events": events}
