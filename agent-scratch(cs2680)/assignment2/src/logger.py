"""标准 JSONL 轨迹日志记录器（TraceLogger）。

按 NDJSON（每行一条独立 JSON 对象）格式实时记录一次 Agent 运行的完整生命周期，
用于 Step 3 的自动化指标统计、Step 4 的失败日志诊断，以及对接 A1 Mads-Lens 可视化回放。

标准事件类型（event_type）：
  - run_start:    任务启动元数据（task_id、model、cwd、prompt、max_steps）
  - llm_response: 每轮模型输出、tool_calls、单轮耗时与 Token 明细（含 cached_tokens）
  - tool_result:  每次工具执行的入参、结果、耗时、输出长度、是否报错
  - loop_guard:   触发死循环保护或旧上下文折叠等 Harness 内部控制事件
  - run_end:      最终运行状态、总步数、总耗时与累计 Token 汇总
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    """返回标准 ISO-8601 格式的 UTC 时间戳字符串，便于跨机器与跨时区日志对齐。"""
    return datetime.now(timezone.utc).isoformat()


class TraceLogger:
    """将 Agent 运行事件逐行追加写入 .jsonl 文件。

    设计要点：
    1. 当 log_path 为 None 时退化为空操作（No-op），调用方无需到处写 `if logger:` 判断。
    2. 每次 log() 后立即 flush()，确保即使进程中途被 Ctrl+C 中断或崩溃，已发生的轨迹也不会丢失。
    3. 支持 with 上下文管理器协议，保证运行结束或异常退出时文件句柄被安全关闭。
    """

    def __init__(self, log_path: Path | None = None) -> None:
        """初始化轨迹日志器。

        Args:
            log_path: 目标 .jsonl 日志文件路径；为 None 时不落盘。
        """
        self.log_path = log_path
        self._fp = None
        if self.log_path is not None:
            # 自动创建父目录（如 madsLoop_logs/），避免因目录不存在报错
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            # 以追加模式 + UTF-8 打开，支持同一文件续写或安全留存历史记录
            self._fp = self.log_path.open("a", encoding="utf-8")

    def log(self, event_type: str, **payload: Any) -> None:
        """将单条结构化事件序列化为一行 JSON 并立即刷入磁盘。

        Args:
            event_type: 事件类型名称（如 'run_start'、'llm_response'、'tool_result'）。
            **payload: 该事件携带的任意可 JSON 序列化字段。
        """
        if self._fp is None:
            return
        record = {
            "ts": _utc_now(),
            "event_type": event_type,
            **payload,
        }
        # ensure_ascii=False 保留中文原文，方便直接阅读与排查日志
        self._fp.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._fp.flush()

    def close(self) -> None:
        """关闭底层文件句柄（幂等，重复调用安全）。"""
        if self._fp is not None:
            self._fp.close()
            self._fp = None

    def __enter__(self) -> TraceLogger:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()
