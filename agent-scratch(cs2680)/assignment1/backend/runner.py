"""子进程管理、实时事件广播与 .jsonl 会话落盘。

【这个文件的核心职责】
如果把整个后端比作一个“直播间”：
- claude CLI 子进程 = 主播（不断往 stdout 输出一行行 JSON 事件）
- RunState          = 直播间状态（保存主播进程句柄、历史弹幕/事件、以及所有观众队列）
- subscribers       = 正在看直播的浏览器客户端（每个客户端分配一个 asyncio.Queue）
- sessions/*.jsonl  = 直播录像（把每一行原始 JSON 落盘，方便以后随时回放）
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from models import RunRequest, RunStatus, SessionSummary

# 计算会话归档目录的路径：
# Path(__file__) 是当前文件 (assignment1/backend/runner.py)
# .resolve().parent 是 assignment1/backend/
# .parent 是 assignment1/
# 所以 SESSIONS_DIR 指向 assignment1/sessions/
SESSIONS_DIR = Path(__file__).resolve().parent.parent / "sessions"
SESSIONS_DIR.mkdir(parents=True, exist_ok=True)  # 如果目录不存在就自动创建

# 【重要避坑参数】
# Python asyncio.StreamReader 的 readline() 默认单行上限只有 64KB。
# 但 Claude Code 读取大文件或执行工具返回长输出时，单行 JSON 经常超过 64KB，
# 如果不调大这个值，运行时会直接抛出 asyncio.exceptions.LimitOverrunError。
STREAM_LINE_LIMIT = 10 * 1024 * 1024  # 10MB


@dataclass
class RunState:
    """内存中维护的一次运行（Run）的完整状态。"""

    run_id: str                    # 本次运行的唯一 ID（前端用它连 SSE）
    prompt: str                    # 本次运行的用户输入
    cwd: str                       # 目标工作目录
    status: RunStatus = "running"  # 运行状态，初始为 running
    session_id: str | None = None  # Claude Code 返回的会话 ID（用于 --resume 和落盘文件名）

    # 指向正在运行的子进程对象，调用 cancel_run() 时需要用它来终止进程
    process: asyncio.subprocess.Process | None = None
    # 标记是否由用户主动取消（用于区分“用户取消”和“进程异常崩溃”）
    cancelled: bool = False

    # 按顺序保存本次运行已经产生的所有事件（用于给“晚连上”的 SSE 客户端补发历史）
    events: list[dict[str, Any]] = field(default_factory=list)

    # 发布-订阅队列列表：每有一个浏览器连上 /stream，就会往这里加一个 asyncio.Queue。
    # 队列里放 dict 表示正常事件，放 None 表示“流已结束，可以断开连接”。
    subscribers: list[asyncio.Queue[dict[str, Any] | None]] = field(default_factory=list)

    # 临时缓冲区：在收到第一条含 session_id 的事件之前，我们不知道该写进哪个文件名，
    # 所以先把前几行暂存这里，等拿到 session_id 后一次性刷入文件。
    _pending_lines: list[str] = field(default_factory=list)

    def broadcast(self, event: dict[str, Any] | None) -> None:
        """把事件推送给所有正在监听的 SSE 客户端。

        参数:
            event: 事件字典；传入 None 作为“结束哨兵”，通知客户端关闭 SSE 流。
        """
        if event is not None:
            self.events.append(event)
        # 用 list(self.subscribers) 复制一份再遍历，避免遍历过程中有客户端断开修改列表
        for queue in list(self.subscribers):
            queue.put_nowait(event)

    def persist_event(self, event: dict[str, Any]) -> None:
        """将单条事件序列化为一行 JSON，实时追加写入 sessions/<session_id>.jsonl。"""
        # ensure_ascii=False 保证中文直接以可读字符写入，而不是 \u4e2d\u6587 转义
        line = json.dumps(event, ensure_ascii=False)

        # 如果还没拿到 session_id（例如刚写入的 user_prompt 事件），先放进暂存区
        if not self.session_id:
            self._pending_lines.append(line)
            return

        session_file = SESSIONS_DIR / f"{self.session_id}.jsonl"
        # 使用 "a"（追加模式）打开文件，这样多轮 --resume 续接时，新事件会接着旧记录往后写
        with session_file.open("a", encoding="utf-8") as f:
            # 如果暂存区里有早期事件，先按顺序补写进去
            if self._pending_lines:
                for buffered in self._pending_lines:
                    f.write(buffered + "\n")
                self._pending_lines.clear()
            f.write(line + "\n")
            f.flush()  # 立刻刷新到磁盘，避免进程意外中断丢失缓冲区数据


# 全局内存字典：通过 run_id 快速查找到对应的 RunState（相当于所有直播间的登记表）
RUNS: dict[str, RunState] = {}


def start_run(req: RunRequest) -> RunState:
    """创建 RunState，记录用户输入，并在后台异步启动 claude 子进程。

    注意：这个函数不会等待 claude 跑完，而是立刻返回 RunState，
    这样 POST /api/runs 可以毫秒级返回 run_id 给前端，让前端马上连上 SSE 看直播。
    """
    run_id = uuid.uuid4().hex[:12]  # 生成 12 位随机十六进制 ID
    run = RunState(
        run_id=run_id,
        prompt=req.prompt,
        cwd=req.cwd,
        session_id=req.session_id,
    )
    RUNS[run_id] = run

    # Claude Code 的 stream-json 输出本身不包含“用户最初输入了什么”，
    # 所以我们手动构造一条 user_prompt 事件，既方便前端展示气泡，也方便历史回放显示标题。
    user_prompt_event = {
        "type": "user_prompt",
        "prompt": req.prompt,
        "cwd": req.cwd,
        "permission_mode": req.permission_mode,
        "timestamp": time.time(),
    }
    run.broadcast(user_prompt_event)
    run.persist_event(user_prompt_event)

    # asyncio.create_task 会把 _run_subprocess 放到后台事件循环中并发执行，不阻塞当前接口返回
    asyncio.create_task(_run_subprocess(run, req))
    return run


async def _run_subprocess(run: RunState, req: RunRequest) -> None:
    """后台协程：实际启动 claude CLI 子进程、逐行读取输出并广播。"""
    # 1. 拼装命令行参数（用列表传参而不是拼接字符串，可以避免空格/引号注入风险）
    cmd = [
        "claude",
        "-p",
        req.prompt,
        "--output-format",
        "stream-json",
        "--verbose",
    ]
    # 根据前端选择的权限模式追加对应的 CLI 参数
    if req.permission_mode == "bypassPermissions":
        cmd.append("--dangerously-skip-permissions")
    elif req.permission_mode != "default":
        cmd.extend(["--permission-mode", req.permission_mode])

    # 如果前端传了 session_id，就加上 --resume 参数，让 Claude Code 延续之前的上下文
    if req.session_id:
        cmd.extend(["--resume", req.session_id])

    # 2. 异步启动子进程
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=req.cwd,                       # 指定子进程的工作目录
            stdout=asyncio.subprocess.PIPE,    # 捕获标准输出（stream-json 事件从这里来）
            stderr=asyncio.subprocess.PIPE,    # 捕获标准错误（报错/警告信息从这里来）
            limit=STREAM_LINE_LIMIT,           # 调大单行缓冲区，防止大 JSON 触发 LimitOverrunError
        )
        run.process = proc
    except FileNotFoundError:
        # 系统 PATH 里找不到 claude 可执行文件
        run.status = "failed"
        err = {
            "type": "run_error",
            "message": "找不到 `claude` 命令，请确认已安装 Claude Code CLI 并在 PATH 中。",
        }
        run.broadcast(err)
        run.broadcast(None)
        return
    except Exception as exc:
        # 其他启动异常（例如权限不足等）
        run.status = "failed"
        err = {"type": "run_error", "message": f"启动子进程失败: {exc}"}
        run.broadcast(err)
        run.broadcast(None)
        return

    # 3. 定义 stdout 读取协程：每读到一行 JSON 就立刻解析、广播、落盘
    async def read_stdout() -> None:
        assert proc.stdout is not None
        while True:
            # await readline() 会一直等到子进程输出换行符，或者子进程关闭 stdout（返回空字节 b""）
            raw_line = await proc.stdout.readline()
            if not raw_line:  # EOF：子进程已经输出完毕
                break

            # 把字节流解码成 UTF-8 字符串，errors="replace" 防止偶发非法字符导致崩溃
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue

            # 尝试把这一行解析成 JSON；如果 CLI 偶尔打印了非 JSON 文本，也兜底包装一下不报错
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                event = {"type": "raw_stdout", "text": line}

            # 提取 session_id：首次运行时，第一条 system/init 事件里会带上官方生成的 session_id
            if not run.session_id and isinstance(event, dict) and event.get("session_id"):
                run.session_id = str(event["session_id"])

            run.broadcast(event)
            run.persist_event(event)

    # 4. 定义 stderr 读取协程：把错误输出也实时发给前端，方便调试
    async def read_stderr() -> None:
        assert proc.stderr is not None
        while True:
            raw_line = await proc.stderr.readline()
            if not raw_line:
                break
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            event = {"type": "stderr", "text": line}
            run.broadcast(event)
            run.persist_event(event)

    # 5. 并发消费 stdout 和 stderr，等待子进程彻底退出
    try:
        # 【关键点】必须用 asyncio.gather 同时读 stdout 和 stderr：
        # 如果只读 stdout 不读 stderr，当 stderr 输出过多写满操作系统管道缓冲区时，子进程会卡死（死锁）。
        await asyncio.gather(read_stdout(), read_stderr())
        exit_code = await proc.wait()

        # 根据退出码和取消标记更新最终状态
        if run.cancelled:
            run.status = "cancelled"
        elif exit_code == 0:
            run.status = "completed"
        else:
            run.status = "failed"
            err = {
                "type": "run_error",
                "exit_code": exit_code,
                "message": f"claude 进程异常退出（exit_code={exit_code}）",
            }
            run.broadcast(err)
            run.persist_event(err)
    except Exception as exc:
        run.status = "failed"
        err = {"type": "run_error", "message": f"读取事件流时出错: {exc}"}
        run.broadcast(err)
        run.persist_event(err)
    finally:
        # 无论成功、失败还是异常，最后一定要发一条 stream_end + None 哨兵，
        # 否则前端的 SSE 连接会永远挂起（一直转圈）。
        end_event = {
            "type": "stream_end",
            "status": run.status,
            "session_id": run.session_id,
        }
        run.broadcast(end_event)
        run.broadcast(None)


async def cancel_run(run_id: str) -> RunState | None:
    """安全中止正在运行的子进程。

    采用“先礼后兵”策略：
    1. 先发 SIGTERM（terminate），给进程机会做清理并优雅退出；
    2. 如果 3 秒内还没退出，再发 SIGKILL（kill）强制杀掉，避免变成孤儿/僵尸进程。
    """
    run = RUNS.get(run_id)
    if not run:
        return None

    run.cancelled = True
    proc = run.process
    # proc.returncode is None 表示子进程目前仍在运行中
    if proc and proc.returncode is None:
        proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=3.0)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()

    run.status = "cancelled"
    return run


def list_sessions() -> list[SessionSummary]:
    """扫描 sessions/*.jsonl 文件，按最近修改时间倒序返回会话摘要列表。"""
    summaries: list[SessionSummary] = []
    if not SESSIONS_DIR.exists():
        return summaries

    # 按文件修改时间（st_mtime）从新到旧排序
    files = sorted(
        SESSIONS_DIR.glob("*.jsonl"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    for path in files:
        session_id = path.stem  # 文件名去掉 .jsonl 后缀就是 session_id
        event_count = 0
        prompt_preview = ""
        total_cost: float | None = None

        with path.open("r", encoding="utf-8", errors="replace") as f:
            for raw in f:
                raw = raw.strip()
                if not raw:
                    continue
                event_count += 1
                try:
                    evt = json.loads(raw)
                except json.JSONDecodeError:
                    continue

                # 取第一条 user_prompt 的前 80 个字作为列表预览标题
                if not prompt_preview and evt.get("type") == "user_prompt":
                    prompt_preview = str(evt.get("prompt", ""))[:80]
                # 提取 result 事件里的总费用
                if evt.get("type") == "result" and evt.get("total_cost_usd") is not None:
                    total_cost = float(evt["total_cost_usd"])

        summaries.append(
            SessionSummary(
                session_id=session_id,
                updated_at=path.stat().st_mtime,
                event_count=event_count,
                prompt_preview=prompt_preview,
                total_cost_usd=total_cost,
            )
        )
    return summaries


def load_session_events(session_id: str) -> list[dict[str, Any]] | None:
    """读取指定 session_id 对应的 .jsonl 文件，解析为完整事件列表供前端回放。"""
    # 【安全细节】Path(session_id).name 只取最后一段文件名，
    # 防止恶意传入 "../../etc/passwd" 这类路径穿越字符读取其他目录的文件。
    safe_id = Path(session_id).name
    session_file = SESSIONS_DIR / f"{safe_id}.jsonl"
    if not session_file.exists():
        return None

    events: list[dict[str, Any]] = []
    with session_file.open("r", encoding="utf-8", errors="replace") as f:
        for raw in f:
            raw = raw.strip()
            if not raw:
                continue
            try:
                events.append(json.loads(raw))
            except json.JSONDecodeError:
                events.append({"type": "raw_line", "text": raw})
    return events
