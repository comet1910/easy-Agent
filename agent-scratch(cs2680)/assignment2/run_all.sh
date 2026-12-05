#!/usr/bin/env bash
# ==============================================================================
# run_all.sh: 批量调度全部评测任务并汇总 Baseline 成绩单
# 用法: ./run_all.sh
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
TASK_FILE="$ROOT_DIR/eval/agent_task_input.json"

# 从任务清单中提取全部 instance_id
TASK_IDS="$(uv run python - "$TASK_FILE" <<'PY'
import json, sys
for t in json.loads(open(sys.argv[1], encoding="utf-8").read()):
    print(t["instance_id"])
PY
)"

echo "[run_all] 开始批量评测，任务清单: $TASK_FILE"

for INSTANCE_ID in $TASK_IDS; do
  # 单题失败不应中断全局评测，确保跑完所有任务再统一汇总
  if ! "$ROOT_DIR/run_task.sh" "$INSTANCE_ID"; then
    echo "[run_all] 警告: 任务 $INSTANCE_ID 执行过程返回非 0，继续下一题..."
  fi
done

echo ""
echo "[run_all] 全部任务执行完毕，正在聚合 patches.json 与 Baseline 指标..."
uv run python "$ROOT_DIR/eval/summarize.py"
