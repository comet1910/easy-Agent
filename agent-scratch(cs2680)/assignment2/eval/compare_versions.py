"""对比两次评测基线（默认 eval/baseline_v0.json 与 eval/baseline_v1.json）的核心指标变化。

用法：
  uv run python eval/compare_versions.py
  uv run python eval/compare_versions.py eval/baseline_v0.json eval/baseline_v1.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent


def main() -> None:
    """读取两份 baseline JSON 并输出 Pass Rate、步数、Token 与逐题状态变化。"""
    p0 = Path(sys.argv[1]) if len(sys.argv) > 1 else EVAL_DIR / "baseline_v0.json"
    p1 = Path(sys.argv[2]) if len(sys.argv) > 2 else EVAL_DIR / "baseline_v1.json"

    if not p0.exists() or not p1.exists():
        raise SystemExit(f"Error: 请确保两份基线文件都存在: {p0} 与 {p1}")

    v0 = json.loads(p0.read_text(encoding="utf-8"))
    v1 = json.loads(p1.read_text(encoding="utf-8"))
    m0 = {t["instance_id"]: t for t in v0["tasks"]}
    m1 = {t["instance_id"]: t for t in v1["tasks"]}

    print("================ Harness 迭代前后对比（v0 -> v1） ================")
    print(f"Pass Rate   : {v0['passed_tasks']}/{v0['total_tasks']} -> {v1['passed_tasks']}/{v1['total_tasks']}")
    print(f"Avg Steps   : {v0['avg_steps']} -> {v1['avg_steps']}")
    print(f"Total Tokens: {v0['total_tokens']} -> {v1['total_tokens']}")
    print(f"Total Cost  : ${v0['total_cost_usd']:.4f} -> ${v1['total_cost_usd']:.4f}\n")

    for iid, t1 in m1.items():
        t0 = m0.get(iid)
        p0_flag = t0["passed"] if t0 else None
        p1_flag = t1["passed"]
        if p0_flag is False and p1_flag is True:
            tag = "FIXED!"
        elif p0_flag is True and p1_flag is False:
            tag = "REGRESSED!"
        elif p0_flag is None:
            tag = "NEW"
        else:
            tag = "SAME"
        print(
            f"{iid:22s} | v0={str(p0_flag):5s} -> v1={str(p1_flag):5s} | "
            f"steps: {t0['steps'] if t0 else '-':>2} -> {t1['steps']:>2} | "
            f"patch_lines: {t0.get('patch_lines', '-') if t0 else '-':>3} -> {t1.get('patch_lines', '-'):>3} | "
            f"time: {t0['latency_s'] if t0 else 0:5.1f}s -> {t1['latency_s']:5.1f}s | {tag}"
        )


if __name__ == "__main__":
    main()
