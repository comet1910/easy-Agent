"""Mads-Loop 核心控制循环（Agentic Loop）与工程护栏。

在 Step 1 最小 ReAct / Tool-Use 闭环的基础上，Step 2 补齐了 4 项生产级能力：
1. API 指数退避重试（call_llm_with_retry）：自动扛住 429 限流、5xx 服务端抖动与网络超时。
2. 重复死循环检测（LoopDetector）：识别连续重复工具调用，先注入警告打断，超限则强制中止。
3. 轻量上下文安全阀（compact_old_tool_outputs）：总字符超阈值时折叠早期长工具输出，保留最近现场。
4. 标准轨迹日志埋点（TraceLogger）：实时记录每轮 LLM 响应、工具耗时、Token 明细与护栏事件。
"""

from __future__ import annotations

import json
import random
import time
from pathlib import Path
from typing import Any

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    OpenAI,
    RateLimitError,
)

from src.logger import TraceLogger
from src.prompts import get_system_prompt
from src.tools import execute_tool, get_tool_schemas

# 允许自动重试的 HTTP 状态码：请求超时(408)、限流(429)及服务端临时故障(5xx)。
# 400 / 401 / 403 / 404 等属于确定性客户端错误，重试无意义，应立即抛出。
RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}


# ==============================================================================
# 1. 工程护栏一：API 指数退避重试
# ==============================================================================
def call_llm_with_retry(
    client: OpenAI,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    max_retries: int = 4,
    base_delay: float = 1.5,
) -> Any:
    """带指数退避与随机抖动的 LLM API 调用，自动恢复临时限流与网络故障。

    Args:
        client: OpenAI 兼容客户端实例。
        model: 模型名称。
        messages: 当前完整对话历史列表。
        tools: 工具 JSON Schema 列表。
        max_retries: 最大重试次数（不含首次请求）。
        base_delay: 退避基础等待秒数，第 k 次重试等待约 base_delay * 2^k 秒。

    Returns:
        OpenAI ChatCompletion 响应对象。

    Raises:
        APIStatusError: 遇到不可重试的 4xx 客户端错误时直接透传。
        RuntimeError: 连续重试 max_retries 次仍失败时抛出。
    """
    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tools,
            )
        except (RateLimitError, APIConnectionError, APITimeoutError) as e:
            last_err = e
        except APIStatusError as e:
            if e.status_code not in RETRYABLE_STATUS_CODES:
                raise
            last_err = e

        if attempt == max_retries:
            break

        # 指数退避 + 0~1s 随机抖动（jitter），避免多任务并发评测时同时重试触发“惊群效应”
        sleep_s = base_delay * (2**attempt) + random.uniform(0, 1.0)
        print(
            f"[Retry] API 请求失败 ({type(last_err).__name__})，"
            f"{sleep_s:.1f}s 后进行第 {attempt + 1}/{max_retries} 次重试..."
        )
        time.sleep(sleep_s)

    raise RuntimeError(f"LLM API 连续重试 {max_retries} 次后仍失败: {last_err}") from last_err


# ==============================================================================
# 2. 工程护栏二：连续重复工具调用（死循环）检测器
# ==============================================================================
class LoopDetector:
    """检测 Agent 是否陷入连续重复调用相同工具与参数的死循环。

    工作原理：
    - 将每次调用的 (tool_name, 规范化后的 JSON 参数) 拼成指纹签名。
    - 若与上一次调用指纹完全一致则累加计数，否则重置计数。
    - 达到 warn_threshold 时返回 'warn'（注入提示引导模型换思路）；
      达到 abort_threshold 时返回 'abort'（强制终止循环，防止烧光额度）。
    """

    def __init__(self, warn_threshold: int = 3, abort_threshold: int = 5) -> None:
        self.warn_threshold = warn_threshold
        self.abort_threshold = abort_threshold
        self._last_sig: str | None = None
        self._repeat_count = 0

    def record(self, tool_name: str, raw_args: str) -> str:
        """记录一次工具调用并返回当前护栏状态：'ok' | 'warn' | 'abort'。"""
        # 对 JSON 参数按键名排序并去除格式空格，确保 '{"a":1}' 与 '{"a": 1}' 识别为同一调用
        try:
            normalized = json.dumps(json.loads(raw_args), sort_keys=True, ensure_ascii=False)
        except Exception:
            normalized = raw_args.strip()
        sig = f"{tool_name}:{normalized}"

        if sig == self._last_sig:
            self._repeat_count += 1
        else:
            self._last_sig = sig
            self._repeat_count = 1

        if self._repeat_count >= self.abort_threshold:
            return "abort"
        if self._repeat_count >= self.warn_threshold:
            return "warn"
        return "ok"


# ==============================================================================
# 3. 工程护栏三：轻量上下文安全阀（旧长工具输出折叠）
# ==============================================================================
def compact_old_tool_outputs(
    messages: list[dict[str, Any]],
    max_total_chars: int = 80_000,
    keep_recent_tools: int = 6,
) -> int:
    """当上下文总字符数超过阈值时，折叠较早的长 tool 输出，仅保留最近若干条完整现场。

    重要协议约束：
    只能缩减 role='tool' 消息的 content 文本，绝对不能删除消息条目本身，
    因为 OpenAI 协议严格要求每条 assistant.tool_calls.id 都必须存在对应的 tool 消息。

    Args:
        messages: 当前对话历史列表（会被原地修改）。
        max_total_chars: 触发折叠的上下文总字符阈值。
        keep_recent_tools: 保持完整不折叠的最近 tool 消息条数。

    Returns:
        本次被折叠的旧 tool 消息条数。
    """
    total_chars = sum(len(str(m.get("content", ""))) for m in messages)
    if total_chars <= max_total_chars:
        return 0

    tool_indices = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
    old_indices = tool_indices[:-keep_recent_tools] if len(tool_indices) > keep_recent_tools else []
    compacted = 0
    for idx in old_indices:
        content = str(messages[idx].get("content", ""))
        # 仅折叠超过 600 字符的旧输出，短消息（如 edit_file 成功回执）直接保留
        if len(content) > 600:
            messages[idx]["content"] = (
                content[:300]
                + f"\n... [历史工具输出已折叠，原长 {len(content)} 字符；如需查看请重新调用工具] ..."
            )
            compacted += 1
    return compacted


def _extract_cached_tokens(usage: Any) -> int:
    """安全提取 Prompt Cache 命中 Token 数（兼容不同模型厂商的 usage 字段差异）。"""
    if usage is None:
        return 0
    details = getattr(usage, "prompt_tokens_details", None)
    return int(getattr(details, "cached_tokens", 0) or 0)


# ==============================================================================
# 4. 核心 Agentic Loop 主函数
# ==============================================================================
def run_agent_loop(
    client: OpenAI,
    model: str,
    prompt: str,
    cwd: Path,
    max_steps: int = 20,
    logger: TraceLogger | None = None,
    task_id: str = "manual",
    profile: str = "v1",
) -> dict[str, Any]:
    """运行 Coding Agent 主循环，直至任务完成、触发护栏中止或达到最大步数上限。

    Args:
        client: 已配置好 base_url 与 api_key 的 OpenAI 兼容客户端。
        model: 要调用的模型名称。
        prompt: 用户的任务描述（如问题描述或修复需求）。
        cwd: Agent 操作的目标代码仓库根目录。
        max_steps: 最大允许的模型交互轮数，用于防止死循环和费用失控。
        logger: 可选的 TraceLogger 实例，用于实时落盘 JSONL 运行轨迹。
        task_id: 任务唯一标识，记录在日志元数据中便于批量评测追踪。
        profile: Harness 配置版本（'v0' 基准版 / 'v1' 增强版），用于严格 A/B 对照实验。

    Returns:
        包含运行状态、步数、最终答复、耗时与累计 Token 统计的汇总字典。
    """
    # 若调用方未传 logger，使用空操作 TraceLogger 避免后续大量判空分支
    trace = logger if logger is not None else TraceLogger(None)
    run_t0 = time.perf_counter()

    # 按 profile 加载对应版本的 System Prompt 与工具 Schema
    system_prompt = get_system_prompt(profile)
    tool_schemas = get_tool_schemas(profile)

    # 维护完整的多轮对话上下文：system（工作流规范） + user（初始任务） + 后续 assistant/tool 交互
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]

    # 初始化运行时累计统计与死循环检测器
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_cached_tokens = 0
    loop_detector = LoopDetector()

    # 记录任务启动元数据事件（包含 profile，确保每份日志可追溯配置版本）
    trace.log(
        "run_start",
        task_id=task_id,
        profile=profile,
        model=model,
        cwd=str(cwd),
        prompt=prompt,
        max_steps=max_steps,
    )

    def _finish(status: str, steps: int, final_response: str) -> dict[str, Any]:
        """统一收尾函数：计算总耗时、写入 run_end 日志并返回标准摘要字典。"""
        total_duration_ms = round((time.perf_counter() - run_t0) * 1000, 1)
        summary = {
            "status": status,
            "steps": steps,
            "final_response": final_response,
            "total_duration_ms": total_duration_ms,
            "total_prompt_tokens": total_prompt_tokens,
            "total_completion_tokens": total_completion_tokens,
            "total_cached_tokens": total_cached_tokens,
        }
        trace.log("run_end", task_id=task_id, **summary)
        return summary

    for step in range(1, max_steps + 1):
        print(f"\n========== Step {step}/{max_steps} ==========")

        # 1. 上下文安全阀检查：若历史总字符过大，先折叠较早的长工具输出
        compacted = compact_old_tool_outputs(messages)
        if compacted > 0:
            print(f"[Context Guard] 已折叠 {compacted} 条历史长工具输出以控制上下文长度。")
            trace.log("loop_guard", step=step, action="compact_context", compacted_count=compacted)

        # 2. 调用 LLM（内置指数退避重试）并统计单轮推理耗时
        llm_t0 = time.perf_counter()
        response = call_llm_with_retry(
            client=client,
            model=model,
            messages=messages,
            tools=tool_schemas,
        )
        llm_ms = round((time.perf_counter() - llm_t0) * 1000, 1)

        # 3. 累加并打印本轮 Token 用量（含 Prompt Cache 命中统计）
        usage_record: dict[str, int] = {}
        if response.usage:
            p_tok = response.usage.prompt_tokens or 0
            c_tok = response.usage.completion_tokens or 0
            cached_tok = _extract_cached_tokens(response.usage)
            total_prompt_tokens += p_tok
            total_completion_tokens += c_tok
            total_cached_tokens += cached_tok
            usage_record = {
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "cached_tokens": cached_tok,
            }
            print(
                f"[Usage] prompt={p_tok}, completion={c_tok}, "
                f"cached={cached_tok}, latency={llm_ms}ms"
            )

        msg = response.choices[0].message

        # 4. 构造干净的 assistant 消息字典写回历史
        #    注意：不要直接 append SDK 的 Pydantic 对象，部分兼容 API 会拒绝多余的 None 字段
        assistant_msg: dict[str, Any] = {
            "role": "assistant",
            "content": msg.content or "",
        }
        serialized_tool_calls: list[dict[str, Any]] = []
        if msg.tool_calls:
            serialized_tool_calls = [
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
            assistant_msg["tool_calls"] = serialized_tool_calls
        messages.append(assistant_msg)

        # 写入本轮 LLM 响应事件日志
        trace.log(
            "llm_response",
            step=step,
            latency_ms=llm_ms,
            content=msg.content or "",
            tool_calls=serialized_tool_calls,
            usage=usage_record,
        )

        if msg.content:
            print(f"[Assistant]\n{msg.content}")

        # 5. 终止条件 1：模型不再发起 tool_calls，说明其认为任务已完成并给出了最终回复
        if not msg.tool_calls:
            print("\n[Done] Agent 已主动结束任务。")
            return _finish(status="completed", steps=step, final_response=msg.content or "")

        # 6. 逐个执行模型请求的 tool_calls，并将每条执行结果（Observation）回填到 messages
        #    注意：OpenAI 协议要求每个 tool_call.id 都必须有一条对应的 role="tool" 响应
        for tc in msg.tool_calls:
            tool_name = tc.function.name
            raw_args = tc.function.arguments or "{}"
            print(f"[Tool Call] {tool_name}({raw_args[:200]})")

            # 死循环检测：先判断本次调用是否连续重复超限
            guard_state = loop_detector.record(tool_name, raw_args)
            if guard_state == "abort":
                print(f"\n[Loop Guard] 检测到连续重复调用 {tool_name}，强制中止以防止死循环。")
                trace.log(
                    "loop_guard",
                    step=step,
                    action="abort_loop",
                    tool_name=tool_name,
                    raw_args=raw_args,
                )
                return _finish(status="loop_detected", steps=step, final_response="")

            # 解析 JSON 参数并执行工具，同时记录工具执行耗时
            tool_t0 = time.perf_counter()
            parsed_args: dict[str, Any] | None = None
            try:
                args = json.loads(raw_args)
                if not isinstance(args, dict):
                    raise ValueError("工具参数必须是 JSON 对象")
                parsed_args = args
            except Exception as e:
                result = f"Error: 参数 JSON 解析失败: {e}。原始参数: {raw_args}"
            else:
                result = execute_tool(tool_name, args, cwd=cwd, profile=profile)
            tool_ms = round((time.perf_counter() - tool_t0) * 1000, 1)

            # 若触发死循环告警阈值，在 Observation 末尾注入强提示引导模型更换策略
            if guard_state == "warn":
                print(f"[Loop Guard] 警告：连续重复调用 {tool_name}，已注入打断提示。")
                trace.log(
                    "loop_guard",
                    step=step,
                    action="warn_loop",
                    tool_name=tool_name,
                    raw_args=raw_args,
                )
                result += (
                    "\n\n[Harness Warning] 你已连续多次使用完全相同的参数调用该工具，"
                    "请停止重复尝试，换一种排查思路或工具。"
                )

            # 写入工具执行结果事件日志
            trace.log(
                "tool_result",
                step=step,
                tool_call_id=tc.id,
                tool_name=tool_name,
                args=parsed_args if parsed_args is not None else raw_args,
                duration_ms=tool_ms,
                output_len=len(result),
                is_error=result.startswith("Error:"),
                output=result,
            )

            # 终端仅打印前 300 字符预览，避免长文件内容或测试日志刷屏
            preview = result[:300].replace("\n", " ")
            print(f"[Tool Result] ({len(result)} chars, {tool_ms}ms) {preview}")

            # 将工具结果按 OpenAI 协议追加到上下文，作为下一轮模型推理的输入
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                }
            )

    # 7. 终止条件 2：达到最大步数仍未结束，强制停止以防止失控
    print(f"\n[Stopped] 达到最大步数上限 ({max_steps})。")
    return _finish(status="max_steps_reached", steps=max_steps, final_response="")
