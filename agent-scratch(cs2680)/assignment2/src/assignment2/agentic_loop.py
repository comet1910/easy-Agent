"""Mads-Loop 核心控制循环（Agentic Loop）。

实现经典的 ReAct / Tool-Use 执行闭环：
  初始化对话历史 -> 请求 LLM -> 解析并执行 tool_calls -> 回填 tool Observation -> 循环直至完成或触达步数上限。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openai import OpenAI

from src.prompts import SYSTEM_PROMPT
from src.tools import TOOL_SCHEMAS, execute_tool


def run_agent_loop(
    client: OpenAI,
    model: str,
    prompt: str,
    cwd: Path,
    max_steps: int = 20,
) -> dict[str, Any]:
    """运行 Coding Agent 主循环，直至任务完成或达到最大步数上限。

    Args:
        client: 已配置好 base_url 与 api_key 的 OpenAI 兼容客户端。
        model: 要调用的模型名称。
        prompt: 用户的任务描述（如问题描述或修复需求）。
        cwd: Agent 操作的目标代码仓库根目录。
        max_steps: 最大允许的模型交互轮数，用于防止死循环和费用失控。

    Returns:
        包含运行状态（status）、步数（steps）、最终答复及累计 Token 统计的汇总字典。
    """
    # 维护完整的多轮对话上下文：
    # - system: 固定系统指令（工作流规范与约束）
    # - user: 初始任务描述
    # 后续每轮会依次追加 assistant（思考/工具调用）和 tool（工具执行结果）消息
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    # 累计本次运行的输入与输出 Token，用于评估成本与上下文增长情况
    total_prompt_tokens = 0
    total_completion_tokens = 0

    for step in range(1, max_steps + 1):
        print(f"\n========== Step {step}/{max_steps} ==========")

        # 1. 调用 LLM：将当前完整对话历史与可用工具 Schema 一起发送给模型
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=TOOL_SCHEMAS,
        )

        # 2. 累加并打印本轮 Token 用量（并非所有兼容端点都保证返回 usage，故先判空）
        if response.usage:
            total_prompt_tokens += response.usage.prompt_tokens or 0
            total_completion_tokens += response.usage.completion_tokens or 0
            print(
                f"[Usage] prompt={response.usage.prompt_tokens}, "
                f"completion={response.usage.completion_tokens}"
            )

        msg = response.choices[0].message

        # 3. 构造干净的 assistant 消息字典写回历史
        #    注意：不要直接 append SDK 的 Pydantic 对象，因为部分兼容 API 会拒绝多余的 None 字段
        assistant_msg: dict[str, Any] = {
            "role": "assistant",
            "content": msg.content or "",
        }
        if msg.tool_calls:
            # 保留模型发起的所有工具调用声明（含唯一 id），以便与后续 role="tool" 消息严格配对
            assistant_msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ]
        messages.append(assistant_msg)

        if msg.content:
            print(f"[Assistant]\n{msg.content}")

        # 4. 终止条件 1：模型未返回任何 tool_calls，说明其认为任务已完成并给出了最终回复
        if not msg.tool_calls:
            print("\n[Done] Agent 已主动结束任务。")
            return {
                "status": "completed",
                "steps": step,
                "final_response": msg.content or "",
                "total_prompt_tokens": total_prompt_tokens,
                "total_completion_tokens": total_completion_tokens,
            }

        # 5. 逐个执行模型请求的 tool_calls，并将每条执行结果（Observation）回填到 messages
        #    注意：OpenAI 协议要求每个 tool_call.id 都必须有一条对应的 role="tool" 响应，缺一不可
        for tc in msg.tool_calls:
            tool_name = tc.function.name
            raw_args = tc.function.arguments or "{}"
            print(f"[Tool Call] {tool_name}({raw_args[:200]})")

            # 解析模型生成的 JSON 参数；若模型输出了畸形 JSON，返回错误文本让模型下一轮自纠
            try:
                args = json.loads(raw_args)
                if not isinstance(args, dict):
                    raise ValueError("工具参数必须是 JSON 对象")
            except Exception as e:
                result = f"Error: 参数 JSON 解析失败: {e}。原始参数: {raw_args}"
            else:
                result = execute_tool(tool_name, args, cwd=cwd)

            # 终端仅打印前 300 字符预览，避免长文件内容或测试输出刷屏
            preview = result[:300].replace("\n", " ")
            print(f"[Tool Result] ({len(result)} chars) {preview}")

            # 将工具结果按 OpenAI 协议追加到上下文，作为下一轮模型推理的输入
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                }
            )

    # 6. 终止条件 2：达到最大步数仍未结束，强制停止以防止死循环
    print(f"\n[Stopped] 达到最大步数上限 ({max_steps})。")
    return {
        "status": "max_steps_reached",
        "steps": max_steps,
        "final_response": "",
        "total_prompt_tokens": total_prompt_tokens,
        "total_completion_tokens": total_completion_tokens,
    }