"""请求与响应的数据模型定义（基于 Pydantic）。

【为什么需要这个文件？】
FastAPI 使用 Pydantic 来定义接口的“数据契约”（也就是前端该传什么字段、后端会返回什么字段）：
1. 自动校验：如果前端漏传了 prompt 或类型不对，FastAPI 会自动返回 422 报错，不用手写一堆 if 判断。
2. 自动文档：访问 http://localhost:8000/docs 时，这里的字段和 description 会自动生成交互式 API 文档。
"""

from typing import Literal
from pydantic import BaseModel, Field

# Literal 表示这个字段只能取下面这 4 个固定字符串之一，防止拼写错误
RunStatus = Literal["running", "completed", "failed", "cancelled"]

# 无头模式下的权限策略：
# - default           : 默认安全模式（只放行只读工具，写文件/Bash 会被自动拒绝）
# - acceptEdits       : 自动放行文件编辑类工具
# - bypassPermissions : 跳过所有工具授权确认（对应 --dangerously-skip-permissions，仅建议在可控目录使用）
PermissionMode = Literal["default", "acceptEdits", "bypassPermissions"]


class RunRequest(BaseModel):
    """前端调用 POST /api/runs 发起一次 Agent 运行时，请求体（JSON）的格式。"""

    # Field(...) 里的 `...` 表示“必填字段”，min_length=1 防止前端传空字符串
    prompt: str = Field(..., min_length=1, description="发送给 Coding Agent 的提示词")
    cwd: str = Field(..., min_length=1, description="Agent 执行任务的目标工作目录（本地路径）")
    # `str | None = None` 表示可选字段；不传时开启新会话，传入已有 session_id 时续接上下文
    session_id: str | None = Field(
        default=None,
        description="可选：传入历史 session_id 以通过 --resume 续接多轮对话",
    )
    permission_mode: PermissionMode = Field(
        default="default",
        description="无头模式下的工具授权策略：default / acceptEdits / bypassPermissions",
    )


class RunResponse(BaseModel):
    """创建、取消运行任务时，后端返回给前端的基础状态信息。"""

    run_id: str                   # 本次运行的唯一编号（由后端生成，用于后续订阅 SSE 流或取消任务）
    status: RunStatus             # 当前状态：running / completed / failed / cancelled
    session_id: str | None = None # Claude Code 分配的会话 ID（刚启动时可能还没收到 init 事件，所以可为空）


class SessionSummary(BaseModel):
    """GET /api/sessions 返回的历史会话列表中，每一条会话的摘要信息。"""

    session_id: str                     # 会话唯一 ID（同时也是 sessions/<session_id>.jsonl 的文件名）
    updated_at: float                   # 文件最后修改的 Unix 时间戳（秒），用于按最近时间排序
    event_count: int                    # 该会话总共记录了多少条 JSON 事件
    prompt_preview: str = ""            # 第一条用户提问的前 80 个字符，方便在前端侧边栏展示标题
    total_cost_usd: float | None = None # 该会话最近一次 result 事件中记录的累计费用（美元）
