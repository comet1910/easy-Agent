import json
from pathlib import Path
from src.tools import truncate_output, execute_tool
from src.logger import TraceLogger
from src.agentic_loop import LoopDetector, compact_old_tool_outputs


def test_truncate_output_keeps_head_and_tail():
    text = "HEAD_" + ("x" * 10000) + "_TAIL_ERROR_SUMMARY"
    out, truncated = truncate_output(text, max_chars=500, head_chars=100, tail_chars=100)
    assert truncated is True
    assert out.startswith("HEAD_")
    assert out.endswith("_TAIL_ERROR_SUMMARY")
    assert "已省略" in out


def test_execute_tool_missing_required_args(tmp_path: Path):
    res = execute_tool("edit_file", {"path": "a.py"}, cwd=tmp_path)
    assert res.startswith("Error:")
    assert "old_str" in res and "new_str" in res


def test_loop_detector_warn_and_abort():
    det = LoopDetector(warn_threshold=3, abort_threshold=5)
    assert det.record("run_bash", '{"command": "pytest"}') == "ok"
    assert det.record("run_bash", '{"command":"pytest"}') == "ok"  # 空格不同但语义相同
    assert det.record("run_bash", '{"command": "pytest"}') == "warn"
    assert det.record("run_bash", '{"command": "pytest"}') == "warn"
    assert det.record("run_bash", '{"command": "pytest"}') == "abort"


def test_compact_old_tool_outputs():
    messages = [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]
    for i in range(8):
        messages.append({"role": "tool", "tool_call_id": f"id_{i}", "content": "A" * 2000})
    count = compact_old_tool_outputs(messages, max_total_chars=5000, keep_recent_tools=3)
    assert count == 5
    assert "已折叠" in messages[2]["content"]
    assert len(messages[-1]["content"]) == 2000  # 最近 3 条保持完整


def test_trace_logger_writes_valid_jsonl(tmp_path: Path):
    log_file = tmp_path / "demo.jsonl"
    with TraceLogger(log_file) as logger:
        logger.log("run_start", task_id="demo")
        logger.log("run_end", status="completed", steps=2)
    lines = log_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["event_type"] == "run_start"
    assert json.loads(lines[1])["status"] == "completed"