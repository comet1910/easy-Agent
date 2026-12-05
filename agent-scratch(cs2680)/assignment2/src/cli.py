"""Mads-Loop 命令行入口模块。

负责加载 .env 环境变量、解析命令行参数（含 --log / --log-dir / --task-id）、
校验目标仓库目录、初始化 OpenAI 兼容客户端与 TraceLogger，并启动核心 Agentic Loop。
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from src.agentic_loop import run_agent_loop
from src.logger import TraceLogger


def main() -> None:
    """CLI 主入口函数：解析参数、按需开启轨迹落盘并运行单次 Coding Agent 任务。"""
    # 1. 从当前工作目录（或父目录）加载 .env 文件中的 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL
    load_dotenv()

    # 2. 定义并解析命令行参数
    parser = argparse.ArgumentParser(description="Mads-Loop: Minimal Coding Agent Harness")
    parser.add_argument("-p", "--prompt", required=True, help="给 Agent 的任务描述")
    parser.add_argument("--cwd", default=".", help="目标代码仓库目录（默认当前目录）")
    parser.add_argument("--model", default=os.getenv("LLM_MODEL"), help="模型名（默认读取 .env）")
    parser.add_argument("--max-steps", type=int, default=20, help="最大循环步数（默认 20）")
    # Step 2 新增：轨迹日志落盘与任务标识参数，便于后续 Step 3 的 run_task.sh 批量调度
    parser.add_argument("--log", action="store_true", help="开启结构化 JSONL 轨迹落盘")
    parser.add_argument("--log-dir", default="madsLoop_logs", help="日志输出目录（默认 madsLoop_logs）")
    parser.add_argument("--task-id", default=None, help="任务标识（用于日志文件名，默认用当前时间戳）")
    parser.add_argument(
        "--profile",
        choices=["v0", "v1"],
        default=os.getenv("HARNESS_PROFILE", "v1"),
        help="Harness 配置版本：v0（初始基线）或 v1（迭代增强版，默认读取 HARNESS_PROFILE 或 v1）",
    )
    args = parser.parse_args()

    # 3. 校验必要的模型 API 配置，缺失时尽早退出并给出清晰提示
    api_key = os.getenv("LLM_API_KEY")
    base_url = os.getenv("LLM_BASE_URL")
    if not api_key or not args.model:
        raise SystemExit("Error: 请在 .env 中配置 LLM_API_KEY 和 LLM_MODEL。")

    # 4. 将目标仓库路径解析为绝对路径并校验存在性，确保所有工具操作都锚定在该目录内
    cwd = Path(args.cwd).resolve()
    if not cwd.is_dir():
        raise SystemExit(f"Error: 目录不存在: {cwd}")

    # 5. 生成任务 ID 与日志路径（仅在传入 --log 时真正落盘）
    task_id = args.task_id or datetime.now().strftime("run_%Y%m%d_%H%M%S")
    log_path = (Path(args.log_dir) / f"{task_id}.jsonl") if args.log else None

    # 6. 初始化 OpenAI 兼容客户端，并通过 with 管理 TraceLogger 生命周期以确保异常时也能关闭文件
    client = OpenAI(base_url=base_url, api_key=api_key)
    with TraceLogger(log_path) as logger:
        summary = run_agent_loop(
            client=client,
            model=args.model,
            prompt=args.prompt,
            cwd=cwd,
            max_steps=args.max_steps,
            logger=logger,
            task_id=task_id,
            profile=args.profile,
        )

    # 7. 打印本次运行的最终摘要与日志保存位置
    print("\n========== Summary ==========")
    print(summary)
    if log_path is not None:
        print(f"[Log] 轨迹已保存至: {log_path.resolve()}")


if __name__ == "__main__":
    main()
