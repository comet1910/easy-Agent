"""Mads-Loop 命令行入口模块。

负责加载 .env 环境变量、解析命令行参数、校验目标仓库目录，
然后初始化 OpenAI 兼容客户端并启动核心 Agentic Loop。
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from src.agentic_loop import run_agent_loop


def main() -> None:
    """CLI 主入口函数：解析参数并运行单次 Coding Agent 任务。"""
    # 1. 从当前工作目录（或父目录）加载 .env 文件中的 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL
    load_dotenv()

    # 2. 定义并解析命令行参数
    parser = argparse.ArgumentParser(description="Mads-Loop: Minimal Coding Agent Harness")
    parser.add_argument("-p", "--prompt", required=True, help="给 Agent 的任务描述")
    parser.add_argument("--cwd", default=".", help="目标代码仓库目录（默认当前目录）")
    parser.add_argument("--model", default=os.getenv("LLM_MODEL"), help="模型名（默认读取 .env）")
    parser.add_argument("--max-steps", type=int, default=20, help="最大循环步数（默认 20）")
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

    # 5. 初始化 OpenAI 兼容客户端（base_url 为 None 时默认连接官方 OpenAI 端点）并启动主循环
    client = OpenAI(base_url=base_url, api_key=api_key)
    summary = run_agent_loop(
        client=client,
        model=args.model,
        prompt=args.prompt,
        cwd=cwd,
        max_steps=args.max_steps,
    )

    # 6. 打印本次运行的最终摘要（状态、步数、累计 Token 等）
    print("\n========== Summary ==========")
    print(summary)


if __name__ == "__main__":
    main()