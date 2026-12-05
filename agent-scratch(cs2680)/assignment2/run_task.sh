#!/usr/bin/env bash
# ==============================================================================
# run_task.sh: 单任务隔离执行、导 Patch 与自动验分脚本
# 用法: ./run_task.sh <instance_id>
#
# 执行流程：
#   1. 从 eval/agent_task_input.json 读取指定任务配置
#   2. 从 eval/repos/ 克隆干净隔离副本到 eval/workspaces/<instance_id>
#   3. 调用 madsLoop (src.cli --log) 执行修复并记录轨迹日志
#   4. 导出标准 git diff 补丁到 eval/patches/<instance_id>.patch
#   5. 强制还原测试文件（防作弊）后运行确定性验收测试，结果写入 eval/results/<instance_id>.json
# ==============================================================================
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "用法: ./run_task.sh <instance_id>"
  exit 1
fi

INSTANCE_ID="$1"
PROFILE="${HARNESS_PROFILE:-v1}"
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
TASK_FILE="$ROOT_DIR/eval/agent_task_input.json"
WORK_DIR="$ROOT_DIR/eval/workspaces/$INSTANCE_ID"
PATCH_FILE="$ROOT_DIR/eval/patches/${INSTANCE_ID}.patch"
RESULT_FILE="$ROOT_DIR/eval/results/${INSTANCE_ID}.json"
LOG_FILE="$ROOT_DIR/madsLoop_logs/${INSTANCE_ID}.jsonl"

# 确保输出目录存在
mkdir -p "$ROOT_DIR/eval/workspaces" "$ROOT_DIR/eval/patches" "$ROOT_DIR/eval/results" "$ROOT_DIR/madsLoop_logs"

# 1. 用 Python 从 agent_task_input.json 解析单条任务配置
#    使用制表符(\t)作为分隔符，避免 test_cmd 中的空格被 bash read 错误拆分
IFS=$'\t' read -r REPO_PATH BASE_COMMIT TEST_CMD TEST_FILES_CSV PROBLEM_B64 < <(
  uv run python - "$TASK_FILE" "$INSTANCE_ID" <<'PY'
import base64, json, sys
tasks = json.loads(open(sys.argv[1], encoding="utf-8").read())
task = next((t for t in tasks if t["instance_id"] == sys.argv[2]), None)
if task is None:
    sys.exit(f"Error: 未找到任务 {sys.argv[2]}")
prob_b64 = base64.b64encode(task["problem_statement"].encode("utf-8")).decode("ascii")
test_files = ",".join(task.get("test_files", []))
print("\t".join([task["repo_path"], task.get("base_commit", "HEAD"), task["test_cmd"], test_files, prob_b64]))
PY
)

# 解码可能包含换行符或引号的 problem_statement
PROBLEM_STATEMENT="$(uv run python -c "import base64, sys; print(base64.b64decode(sys.argv[1]).decode('utf-8'))" "$PROBLEM_B64")"

echo "============================================================"
echo "[run_task] 开始执行任务: $INSTANCE_ID (profile=$PROFILE)"
echo "============================================================"

# 2. 重建干净的隔离工作区，并清理该任务上一次残留的日志（避免追加混入旧记录）
rm -rf "$WORK_DIR" "$LOG_FILE"
git clone -q "$ROOT_DIR/$REPO_PATH" "$WORK_DIR"
(cd "$WORK_DIR" && git checkout -q "$BASE_COMMIT")

# 3. 运行 madsLoop（临时关闭 errexit，确保即便 Agent 异常退出也能继续导 Patch 与记录结果）
set +e
uv run python -m src.cli \
  --cwd "$WORK_DIR" \
  --task-id "$INSTANCE_ID" \
  --profile "$PROFILE" \
  --log \
  --max-steps 20 \
  -p "$PROBLEM_STATEMENT"
AGENT_EXIT=$?
set -e

# 4. 导出标准 git diff Patch
#    - v0: 原始行为，直接 git diff（无法捕获未跟踪的新建文件）
#    - v1: 先清理缓存并 git add -N .（intent-to-add），确保新建文件完整进入 Patch
if [ "$PROFILE" = "v0" ]; then
  (cd "$WORK_DIR" && git diff > "$PATCH_FILE")
else
  (cd "$WORK_DIR" && rm -rf .pytest_cache __pycache__ && git add -N . && git diff > "$PATCH_FILE")
fi

# 5. 严格 Patch 判分（对齐 SWE-bench / CS2680 评测标准）：
#    在一个全新的干净克隆目录中 git apply 导出的 Patch，再强制还原测试文件并运行验收测试。
#    这样可彻底杜绝“空 Patch 假通过”或“未跟踪文件污染工作区”导致的误判。
VERIFY_DIR="$ROOT_DIR/eval/workspaces/${INSTANCE_ID}__verify"
rm -rf "$VERIFY_DIR"
git clone -q "$ROOT_DIR/$REPO_PATH" "$VERIFY_DIR"
(cd "$VERIFY_DIR" && git checkout -q "$BASE_COMMIT")

TEST_EXIT=1
TEST_OUTPUT=""

if [ ! -s "$PATCH_FILE" ]; then
  TEST_OUTPUT="Error: 导出的 Patch 为空（0 行），按 SWE-bench 标准直接判为失败。"
else
  set +e
  APPLY_OUTPUT="$(cd "$VERIFY_DIR" && git apply "$PATCH_FILE" 2>&1)"
  APPLY_EXIT=$?
  set -e

  if [ "$APPLY_EXIT" -ne 0 ]; then
    TEST_OUTPUT="Error: git apply 失败（exit=${APPLY_EXIT}）:\n${APPLY_OUTPUT}"
  else
    # 防作弊校验：强制还原测试文件，防止 Agent 通过修改单测“假通过”
    if [ -n "$TEST_FILES_CSV" ]; then
      IFS=',' read -ra TFILES <<< "$TEST_FILES_CSV"
      (cd "$VERIFY_DIR" && git checkout -- "${TFILES[@]}")
    fi

    set +e
    TEST_OUTPUT="$(cd "$VERIFY_DIR" && eval "$TEST_CMD" 2>&1)"
    TEST_EXIT=$?
    set -e
  fi
fi

# 清理临时验分目录，保持 workspaces 整洁
rm -rf "$VERIFY_DIR"

PASSED="false"
if [ "$TEST_EXIT" -eq 0 ]; then
  PASSED="true"
fi

# 6. 将单任务判分结果写入 eval/results/<instance_id>.json
uv run python - "$RESULT_FILE" "$INSTANCE_ID" "$PASSED" "$AGENT_EXIT" "$TEST_EXIT" "$PATCH_FILE" "$TEST_OUTPUT" <<'PY'
import json, sys
from pathlib import Path
result_path, instance_id, passed_str, agent_exit, test_exit, patch_file, test_output = sys.argv[1:8]
patch_text = Path(patch_file).read_text(encoding="utf-8") if Path(patch_file).exists() else ""
record = {
    "instance_id": instance_id,
    "passed": passed_str == "true",
    "agent_exit_code": int(agent_exit),
    "test_exit_code": int(test_exit),
    "patch_lines": len(patch_text.splitlines()),
    "test_output": test_output[-2000:],
}
Path(result_path).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
PY

echo "[run_task] 完成: $INSTANCE_ID | passed=$PASSED | patch=$PATCH_FILE"
