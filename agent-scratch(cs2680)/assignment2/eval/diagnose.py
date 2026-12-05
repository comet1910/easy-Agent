"""读取 baseline_summary.json、results/*.json 与 madsLoop_logs/*.jsonl，打印失败任务诊断报告。

用法：
  - 查看所有失败任务：uv run python eval/diagnose.py
  - 查看指定单个任务：uv run python eval/diagnose.py hard_newfile_01
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT_DIR / "eval"
LOGS_DIR = ROOT_DIR / "madsLoop_logs"


def inspect_task(instance_id: str, log_dir: Path = LOGS_DIR) -> None:
    """打印单个任务的完整工具调用轨迹、护栏触发情况与验收测试失败堆栈。

    Args:
        instance_id: 要诊断的任务 ID。
        log_dir: 日志所在目录，默认读取 madsLoop_logs/。
    """
    result_path = EVAL_DIR / "results" / f"{instance_id}.json"
    log_path = log_dir / f"{instance_id}.jsonl"

    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    print("=" * 76)
    print(
        f"任务: {instance_id} | passed={result.get('passed')} | "
        f"patch_lines={result.get('patch_lines', 0)}"
    )
    print("=" * 76)

    if not log_path.exists():
        print("  (未找到日志文件)")
        return

    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        evt = json.loads(line)
        etype = evt.get("event_type")
        step = evt.get("step", "-")
        if etype == "tool_result":
            flag = "ERROR" if evt.get("is_error") else "OK   "
            out_preview = str(evt.get("output", "")).replace("\n", " ")[:140]
            print(
                f"  [Step {step:>2}] Tool {evt['tool_name']:11s} | {flag} | "
                f"{evt.get('duration_ms', 0):6.1f}ms | {out_preview}"
            )
        elif etype == "loop_guard":
            print(f"  [Step {step:>2}] *** LOOP GUARD: {evt.get('action')} ***")
        elif etype == "run_end":
            total_tok = evt.get("total_prompt_tokens", 0) + evt.get("total_completion_tokens", 0)
            print(
                f"  [End] status={evt.get('status')} | steps={evt.get('steps')} | "
                f"tokens={total_tok}"
            )

    if not result.get("passed"):
        print("\n--- 验收测试输出（末尾） ---")
        print(result.get("test_output", "(无输出)")[-800:])
    print()


def main() -> None:
    """命令行入口：支持按参数诊断指定任务，或默认自动诊断全部失败任务。"""
    if len(sys.argv) > 1:
        for iid in sys.argv[1:]:
            inspect_task(iid)
        return

    summary_path = EVAL_DIR / "baseline_summary.json"
    if not summary_path.exists():
        raise SystemExit(f"Error: 未找到 {summary_path}，请先运行 ./run_all.sh")

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    failed = [t["instance_id"] for t in summary["tasks"] if not t["passed"]]
    if not failed:
        print("所有任务均已通过！可传入具体 instance_id 查看成功轨迹。")
        return
    print(f"共发现 {len(failed)} 个失败任务：{failed}\n")
    for iid in failed:
        inspect_task(iid)


if __name__ == "__main__":
    main()
