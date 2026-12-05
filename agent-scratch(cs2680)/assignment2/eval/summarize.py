"""聚合所有任务的 Patch、判分结果与 JSONL 轨迹日志，生成 patches.json 与 Baseline 成绩单。

本脚本在 run_all.sh 结束时自动调用，负责三件事：
1. 将 eval/patches/*.patch 汇总为 CS2680 提交规范要求的 patches.json。
2. 解析 madsLoop_logs/*.jsonl 提取步数、LLM/工具耗时、Token（含缓存命中）及护栏次数，并估算费用。
3. 打印终端 Baseline 成绩单表格，同时落盘 eval/baseline_summary.json 供 Step 4 做 A/B 对比。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT_DIR / "eval"
LOGS_DIR = ROOT_DIR / "madsLoop_logs"

# 默认参考单价（USD / 1M tokens），请按实际使用的模型定价自行调整
PRICE_INPUT_PER_M = 0.27
PRICE_CACHED_PER_M = 0.07
PRICE_OUTPUT_PER_M = 1.10


def _parse_trace(log_path: Path) -> dict[str, Any]:
    """从单任务的 .jsonl 轨迹日志中提取耗时、步数、Token 与护栏统计。

    Args:
        log_path: 对应任务的 .jsonl 日志文件路径。

    Returns:
        结构化指标字典；若日志不存在，返回 status='missing_log' 的默认值。
    """
    stats: dict[str, Any] = {
        "status": "missing_log",
        "steps": 0,
        "total_duration_ms": 0.0,
        "llm_duration_ms": 0.0,
        "tool_duration_ms": 0.0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "cached_tokens": 0,
        "tool_errors": 0,
        "loop_guards": 0,
    }
    if not log_path.exists():
        return stats

    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        evt = json.loads(line)
        etype = evt.get("event_type")
        if etype == "llm_response":
            # 累加纯模型推理耗时，用于定位瓶颈在模型还是工具
            stats["llm_duration_ms"] += float(evt.get("latency_ms", 0.0))
        elif etype == "tool_result":
            stats["tool_duration_ms"] += float(evt.get("duration_ms", 0.0))
            if evt.get("is_error"):
                stats["tool_errors"] += 1
        elif etype == "loop_guard":
            stats["loop_guards"] += 1
        elif etype == "run_end":
            # run_end 事件记录本次运行的最终状态与权威累计统计
            stats["status"] = evt.get("status", "unknown")
            stats["steps"] = int(evt.get("steps", 0))
            stats["total_duration_ms"] = float(evt.get("total_duration_ms", 0.0))
            stats["prompt_tokens"] = int(evt.get("total_prompt_tokens", 0))
            stats["completion_tokens"] = int(evt.get("total_completion_tokens", 0))
            stats["cached_tokens"] = int(evt.get("total_cached_tokens", 0))
    return stats


def _estimate_cost_usd(prompt_tok: int, cached_tok: int, completion_tok: int) -> float:
    """按非缓存输入 + 缓存命中输入 + 输出分别估算美元费用。"""
    non_cached = max(0, prompt_tok - cached_tok)
    cost = (
        (non_cached / 1_000_000) * PRICE_INPUT_PER_M
        + (cached_tok / 1_000_000) * PRICE_CACHED_PER_M
        + (completion_tok / 1_000_000) * PRICE_OUTPUT_PER_M
    )
    return round(cost, 6)


def main() -> None:
    """汇总全部任务数据，写出 patches.json 与 baseline_summary.json 并打印成绩单。"""
    tasks = json.loads((EVAL_DIR / "agent_task_input.json").read_text(encoding="utf-8"))
    patches_bundle: list[dict[str, str]] = []
    rows: list[dict[str, Any]] = []

    for task in tasks:
        iid = task["instance_id"]
        patch_path = EVAL_DIR / "patches" / f"{iid}.patch"
        result_path = EVAL_DIR / "results" / f"{iid}.json"
        log_path = LOGS_DIR / f"{iid}.jsonl"

        patch_text = patch_path.read_text(encoding="utf-8") if patch_path.exists() else ""
        patches_bundle.append({"instance_id": iid, "model_patch": patch_text})

        result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
        trace = _parse_trace(log_path)
        cost = _estimate_cost_usd(
            trace["prompt_tokens"], trace["cached_tokens"], trace["completion_tokens"]
        )

        rows.append(
            {
                "instance_id": iid,
                "difficulty": task.get("difficulty", "-"),
                "passed": bool(result.get("passed", False)),
                "patch_lines": int(result.get("patch_lines", 0)),
                "status": trace["status"],
                "steps": trace["steps"],
                "total_tokens": trace["prompt_tokens"] + trace["completion_tokens"],
                "cached_tokens": trace["cached_tokens"],
                "cost_usd": cost,
                "latency_s": round(trace["total_duration_ms"] / 1000.0, 2),
                "llm_s": round(trace["llm_duration_ms"] / 1000.0, 2),
                "tool_s": round(trace["tool_duration_ms"] / 1000.0, 2),
                "tool_errors": trace["tool_errors"],
            }
        )

    # 1. 输出标准 patches.json（对齐 SWE-bench / CS2680 提交格式）
    patches_out = ROOT_DIR / "patches.json"
    patches_out.write_text(json.dumps(patches_bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 2. 计算整体 Baseline 汇总指标并落盘
    n = len(rows)
    passed_cnt = sum(1 for r in rows if r["passed"])
    summary = {
        "total_tasks": n,
        "passed_tasks": passed_cnt,
        "pass_rate": round(passed_cnt / n, 4) if n else 0.0,
        "total_tokens": sum(r["total_tokens"] for r in rows),
        "avg_tokens": round(sum(r["total_tokens"] for r in rows) / n, 1) if n else 0.0,
        "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 6),
        "avg_steps": round(sum(r["steps"] for r in rows) / n, 2) if n else 0.0,
        "avg_latency_s": round(sum(r["latency_s"] for r in rows) / n, 2) if n else 0.0,
        "tasks": rows,
    }
    summary_out = EVAL_DIR / "baseline_summary.json"
    summary_out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 3. 打印终端 Baseline 成绩单表格
    print("\n================ Mads-Loop Baseline 成绩单 ================")
    header = (
        f"{'instance_id':18s} | {'pass':5s} | {'status':17s} | {'steps':5s} | "
        f"{'tokens':8s} | {'cost($)':8s} | {'time(s)':7s} | {'err':3s}"
    )
    print(header)
    print("-" * len(header))
    for r in rows:
        flag = "PASS" if r["passed"] else "FAIL"
        print(
            f"{r['instance_id']:18s} | {flag:5s} | {r['status']:17s} | "
            f"{r['steps']:5d} | {r['total_tokens']:8d} | {r['cost_usd']:8.4f} | "
            f"{r['latency_s']:7.2f} | {r['tool_errors']:3d}"
        )
    print("-" * len(header))
    print(
        f"Pass Rate: {passed_cnt}/{n} ({summary['pass_rate'] * 100:.1f}%) | "
        f"Total Tokens: {summary['total_tokens']} | "
        f"Total Cost: ${summary['total_cost_usd']:.4f} | "
        f"Avg Steps: {summary['avg_steps']} | "
        f"Avg Latency: {summary['avg_latency_s']}s"
    )
    print(f"[Saved] patches.json -> {patches_out}")
    print(f"[Saved] baseline_summary.json -> {summary_out}")


if __name__ == "__main__":
    main()
