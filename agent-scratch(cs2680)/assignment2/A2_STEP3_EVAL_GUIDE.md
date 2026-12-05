# A2 Step 3 详细实操指南：搭建自动化评测管道（`run_task.sh` & `run_all.sh`）

> 目标：围绕 Step 2 完成的 `src.cli --log --task-id`，搭建一套**可隔离、可复现、全自动判分**的评测管道，实现单任务出 Patch（`run_task.sh`）、批量调度与汇总（`run_all.sh` + `patches.json`），并跑出你的第一份 **Baseline 成绩单**（Pass Rate / Tokens / Cost / Latency / Steps）。

```text
  eval/agent_task_input.json (任务清单)
                 │
                 ▼
            run_all.sh
                 │  逐题调度
                 ▼
       run_task.sh <instance_id>
         ├── 1. 从 eval/repos/ 克隆干净隔离副本到 eval/workspaces/<id>
         ├── 2. 运行 uv run python -m src.cli --cwd ... --task-id <id> --log
         ├── 3. 导出 git diff -> eval/patches/<id>.patch
         └── 4. 还原测试文件（防作弊）+ 跑 pytest 验分 -> eval/results/<id>.json
                 │
                 ▼
         eval/summarize.py
         ├── 聚合生成 patches.json（对齐 CS2680 提交规范）
         └── 汇总 madsLoop_logs/*.jsonl + results/*.json -> Baseline 成绩单
```

下面按 **6 个小步**手把手搭建，每一步都可以单独验证。

---

## 1. 规划评测目录结构与任务清单格式

在 `assignment2/` 下新增 `eval/` 目录以及根目录的两个核心 Shell 脚本：

```text
assignment2/
├── src/                        # Step 1 & 2 完成的 madsLoop 源码
├── madsLoop_logs/              # 每道题的 <instance_id>.jsonl 轨迹日志
├── eval/
│   ├── agent_task_input.json   # 任务清单（对齐 CS2680 字段规范）
│   ├── repos/                  # 本地基准 Git 仓库（只读基准，不被直接修改）
│   ├── workspaces/             # 每次运行前自动重建的临时隔离工作区
│   ├── patches/                # 单任务导出的 <instance_id>.patch
│   ├── results/                # 单任务判分结果 <instance_id>.json
│   └── summarize.py            # 聚合 patches.json 与日志，打印 Baseline 成绩单
├── run_task.sh                 # 单任务运行、导 Patch 与自动验分脚本
└── run_all.sh                  # 批量评测总入口脚本
```

先创建目录与空文件：

```bash
cd assignment2
mkdir -p eval/repos eval/workspaces eval/patches eval/results
touch eval/summarize.py run_task.sh run_all.sh
chmod +x run_task.sh run_all.sh
```

### 任务清单格式（`eval/agent_task_input.json`）

对齐 CS2680 的 `agent_task_input.json` 字段约定，每道任务包含以下字段：

```json
[
  {
    "instance_id": "mini_stats_01",
    "repo_path": "eval/repos/mini_stats",
    "base_commit": "HEAD",
    "difficulty": "easy",
    "test_files": ["test_stats.py"],
    "test_cmd": "uv run pytest -q",
    "problem_statement": "stats.py 中的 mean() 在空列表时未抛出 ValueError，median() 在偶数长度列表时计算结果错误。请定位并修复 stats.py，确保所有测试通过。"
  }
]
```

> **为什么要显式记录 `test_files`？**  
> 在真实评测中，弱模型有时会“偷懒修改测试文件”来让 `pytest` 变绿！`run_task.sh` 在执行最终验收测试前，会用 `git checkout -- <test_files>` 强制还原测试文件，确保 Agent 只能靠真正修好业务代码通过测试。

---

## 2. 构造可复现的本地 Eval Set（含分层难度 + 1 道不可解题）

为了让后续 Step 4（失败诊断与 Harness 迭代）有足够丰富的观察样本，建议准备 **5～6 道分层任务**，覆盖不同场景：

| `instance_id` | 难度 | 考察点 |
| :--- | :---: | :--- |
| `mini_stats_01` | Easy | 单文件逻辑与边界 Bug（验证基线是否正常工作） |
| `mini_parser_01` | Medium | 多文件调用链 + 配置解析 Bug（考察 `grep_search` 与跨文件定位） |
| `mini_cache_01` | Medium | LRU 缓存淘汰顺序与容量边界 Bug（考察读懂报错堆栈与精准 `edit_file`） |
| `mini_text_01` | Hard | 多处相似代码片段 + 易触发长测试输出（考察唯一匹配与头尾截断） |
| `mini_unsolvable_01` | Unsolvable | 故意依赖外部不存在的私有接口或需求矛盾（用于演练 CS2680 要求的“识别不可解任务”） |

### 一键初始化前 3 个本地基准 Git 仓库（示例脚本）

你可以先建一个初始化脚本 `eval/setup_eval_repos.py` 来自动生成干净的基准 Git 仓库和 `eval/agent_task_input.json`（之后随时可以按同样模板往里扩充更多题目）：

```python
"""初始化本地 Eval Set 的基准 Git 仓库与 agent_task_input.json。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPOS_DIR = ROOT / "repos"


def _init_git_repo(repo_dir: Path, files: dict[str, str]) -> None:
    """创建干净目录、写入初始文件并提交为初始 Git Commit。"""
    if repo_dir.exists():
        shutil.rmtree(repo_dir)
    repo_dir.mkdir(parents=True)
    for rel_path, content in files.items():
        target = repo_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "eval@cs2680.local"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "CS2680 Eval"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial buggy baseline"], cwd=repo_dir, check=True)


def main() -> None:
    # 任务 1：Easy - 单文件边界与算法 Bug
    _init_git_repo(
        REPOS_DIR / "mini_stats",
        {
            "stats.py": (
                "def mean(nums: list[float]) -> float:\n"
                "    return sum(nums) / len(nums)\n\n"
                "def median(nums: list[float]) -> float:\n"
                "    if not nums:\n"
                "        raise ValueError('nums cannot be empty')\n"
                "    s = sorted(nums)\n"
                "    mid = len(s) // 2\n"
                "    return float(s[mid])\n"
            ),
            "test_stats.py": (
                "import pytest\n"
                "from stats import mean, median\n\n"
                "def test_mean_normal():\n"
                "    assert mean([2, 4, 6]) == 4.0\n\n"
                "def test_mean_empty():\n"
                "    with pytest.raises(ValueError):\n"
                "        mean([])\n\n"
                "def test_median_odd():\n"
                "    assert median([3, 1, 2]) == 2.0\n\n"
                "def test_median_even():\n"
                "    assert median([1, 2, 3, 4]) == 2.5\n"
            ),
        },
    )

    # 任务 2：Medium - 多文件配置解析 Bug（支持注释、空格与等号值）
    _init_git_repo(
        REPOS_DIR / "mini_parser",
        {
            "loader.py": (
                "from parser_core import parse_line\n\n"
                "def load_config(text: str) -> dict[str, str]:\n"
                "    cfg = {}\n"
                "    for raw in text.splitlines():\n"
                "        item = parse_line(raw)\n"
                "        if item:\n"
                "            k, v = item\n"
                "            cfg[k] = v\n"
                "    return cfg\n"
            ),
            "parser_core.py": (
                "def parse_line(line: str) -> tuple[str, str] | None:\n"
                "    s = line.strip()\n"
                "    if not s:\n"
                "        return None\n"
                "    # Bug 1: 未忽略 # 开头的注释行\n"
                "    # Bug 2: split('=') 未限制拆分次数，值中含 '=' 时会报错\n"
                "    k, v = s.split('=')\n"
                "    return k, v\n"
            ),
            "test_loader.py": (
                "from loader import load_config\n\n"
                "def test_comments_and_spaces():\n"
                "    text = '# comment\\n  host = localhost  \\n\\nport = 8080'\n"
                "    assert load_config(text) == {'host': 'localhost', 'port': '8080'}\n\n"
                "def test_value_with_equals():\n"
                "    text = 'dsn=postgres://u:p@h/db?sslmode=require'\n"
                "    assert load_config(text) == {'dsn': 'postgres://u:p@h/db?sslmode=require'}\n"
            ),
        },
    )

    # 任务 3：Medium - LRU 缓存淘汰顺序 Bug
    _init_git_repo(
        REPOS_DIR / "mini_cache",
        {
            "lru.py": (
                "from collections import OrderedDict\n\n"
                "class LRUCache:\n"
                "    def __init__(self, capacity: int) -> None:\n"
                "        if capacity <= 0:\n"
                "            raise ValueError('capacity must be positive')\n"
                "        self.capacity = capacity\n"
                "        self._data: OrderedDict[str, int] = OrderedDict()\n\n"
                "    def get(self, key: str) -> int | None:\n"
                "        if key not in self._data:\n"
                "            return None\n"
                "        # Bug 1: get 访问后忘记将 key 移动到最近使用端\n"
                "        return self._data[key]\n\n"
                "    def put(self, key: str, value: int) -> None:\n"
                "        if key in self._data:\n"
                "            self._data[key] = value\n"
                "            return\n"
                "        self._data[key] = value\n"
                "        if len(self._data) > self.capacity:\n"
                "            # Bug 2: popitem(last=True) 淘汰了最新插入的，应该淘汰最久未使用的\n"
                "            self._data.popitem(last=True)\n"
            ),
            "test_lru.py": (
                "from lru import LRUCache\n\n"
                "def test_lru_eviction_order():\n"
                "    c = LRUCache(2)\n"
                "    c.put('a', 1)\n"
                "    c.put('b', 2)\n"
                "    assert c.get('a') == 1  # 'a' 变为最近使用\n"
                "    c.put('c', 3)           # 应淘汰 'b'\n"
                "    assert c.get('b') is None\n"
                "    assert c.get('a') == 1\n"
                "    assert c.get('c') == 3\n\n"
                "def test_lru_update_refreshes_recency():\n"
                "    c = LRUCache(2)\n"
                "    c.put('a', 1)\n"
                "    c.put('b', 2)\n"
                "    c.put('a', 10)          # 更新 'a' 也应刷新其活跃度\n"
                "    c.put('c', 3)           # 应淘汰 'b'\n"
                "    assert c.get('b') is None\n"
                "    assert c.get('a') == 10\n"
            ),
        },
    )

    tasks = [
        {
            "instance_id": "mini_stats_01",
            "repo_path": "eval/repos/mini_stats",
            "base_commit": "HEAD",
            "difficulty": "easy",
            "test_files": ["test_stats.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "请运行 pytest 找出失败用例并修复 stats.py 中的问题，确保所有测试通过。",
        },
        {
            "instance_id": "mini_parser_01",
            "repo_path": "eval/repos/mini_parser",
            "base_commit": "HEAD",
            "difficulty": "medium",
            "test_files": ["test_loader.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "配置加载器无法正确处理 # 注释行、键值前后空格以及包含 '=' 的配置值。请排查相关代码并修复，确保测试全部通过。",
        },
        {
            "instance_id": "mini_cache_01",
            "repo_path": "eval/repos/mini_cache",
            "base_commit": "HEAD",
            "difficulty": "medium",
            "test_files": ["test_lru.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "LRUCache 的淘汰策略不符合最近最少使用（LRU）语义，请通过测试定位问题并修复 lru.py。",
        },
    ]

    (ROOT / "agent_task_input.json").write_text(
        json.dumps(tasks, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"已初始化 {len(tasks)} 个基准任务到 {ROOT / 'agent_task_input.json'}")


if __name__ == "__main__":
    main()
```

运行初始化脚本：

```bash
cd assignment2
uv run python eval/setup_eval_repos.py
```

> **如何对接官方 SWE-bench Pro / Lite（Docker 版）？**  
> 如果你有 Docker 环境并拉取了 SWE-bench 镜像，只需把下面 `run_task.sh` 中“克隆本地 Git 仓库 + 本机运行”的两行，替换为 `docker run --rm -v ... <image_name> ...`，外层的 `agent_task_input.json`、`patches.json` 和 `summarize.py` 完全复用，无需改动架构。

---

## 3. 编写单任务执行脚本（`run_task.sh`）

`run_task.sh` 接收一个参数 `<instance_id>`，严格完成 **隔离 → 运行 Agent → 导 Patch → 还原测试文件 → 自动验分** 五步闭环。

在 `assignment2/run_task.sh` 中写入：

```bash
#!/usr/bin/env bash
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "用法: ./run_task.sh <instance_id>"
  exit 1
fi

INSTANCE_ID="$1"
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
TASK_FILE="$ROOT_DIR/eval/agent_task_input.json"
WORK_DIR="$ROOT_DIR/eval/workspaces/$INSTANCE_ID"
PATCH_FILE="$ROOT_DIR/eval/patches/${INSTANCE_ID}.patch"
RESULT_FILE="$ROOT_DIR/eval/results/${INSTANCE_ID}.json"
LOG_FILE="$ROOT_DIR/madsLoop_logs/${INSTANCE_ID}.jsonl"

# 1. 用 Python 从 agent_task_input.json 安全读取单条任务字段（无需额外安装 jq）
read -r REPO_PATH BASE_COMMIT TEST_CMD TEST_FILES_CSV PROBLEM_B64 < <(
  uv run python - "$TASK_FILE" "$INSTANCE_ID" <<'PY'
import base64, json, sys
tasks = json.loads(open(sys.argv[1], encoding="utf-8").read())
task = next((t for t in tasks if t["instance_id"] == sys.argv[2]), None)
if task is None:
    sys.exit(f"Error: 未找到任务 {sys.argv[2]}")
prob_b64 = base64.b64encode(task["problem_statement"].encode("utf-8")).decode("ascii")
test_files = ",".join(task.get("test_files", []))
print(task["repo_path"], task.get("base_commit", "HEAD"), repr(task["test_cmd"]), repr(test_files), prob_b64)
PY
)

# 去掉 Python repr 的外层引号，并解码多行 problem_statement
TEST_CMD="${TEST_CMD:1:${#TEST_CMD}-2}"
TEST_FILES_CSV="${TEST_FILES_CSV:1:${#TEST_FILES_CSV}-2}"
PROBLEM_STATEMENT="$(uv run python -c "import base64, sys; print(base64.b64decode(sys.argv[1]).decode('utf-8'))" "$PROBLEM_B64")"

echo "============================================================"
echo "[run_task] 开始执行任务: $INSTANCE_ID"
echo "============================================================"

# 2. 重建干净的隔离工作区，并清理该任务上一次残留的日志
rm -rf "$WORK_DIR" "$LOG_FILE"
git clone -q "$ROOT_DIR/$REPO_PATH" "$WORK_DIR"
(cd "$WORK_DIR" && git checkout -q "$BASE_COMMIT")

# 3. 运行 madsLoop（即使 Agent 返回非 0 也不中断后续导出 Patch 与验分）
set +e
uv run python -m src.cli \
  --cwd "$WORK_DIR" \
  --task-id "$INSTANCE_ID" \
  --log \
  --max-steps 20 \
  -p "$PROBLEM_STATEMENT"
AGENT_EXIT=$?
set -e

# 4. 导出标准 git diff Patch（只记录工作区相对基准 Commit 的改动）
(cd "$WORK_DIR" && git diff > "$PATCH_FILE")

# 5. 防作弊：强制还原测试文件后再运行确定性验收测试
if [ -n "$TEST_FILES_CSV" ]; then
  IFS=',' read -ra TFILES <<< "$TEST_FILES_CSV"
  (cd "$WORK_DIR" && git checkout -- "${TFILES[@]}")
fi

set +e
TEST_OUTPUT="$(cd "$WORK_DIR" && eval "$TEST_CMD" 2>&1)"
TEST_EXIT=$?
set -e

PASSED="false"
if [ "$TEST_EXIT" -eq 0 ]; then
  PASSED="true"
fi

# 6. 写入单任务判分结果 JSON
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
```

---

## 4. 编写日志聚合与 Baseline 统计脚本（`eval/summarize.py`）

把聚合 `patches.json`、解析 `madsLoop_logs/*.jsonl`、估算费用和打印 Baseline 成绩单的逻辑全部收口到 `eval/summarize.py`：

```python
"""聚合所有任务的 Patch、判分结果与 JSONL 轨迹日志，生成 patches.json 与 Baseline 成绩单。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT_DIR / "eval"
LOGS_DIR = ROOT_DIR / "madsLoop_logs"

# 默认参考单价（USD / 1M tokens），可按你实际使用的模型自行调整
PRICE_INPUT_PER_M = 0.27
PRICE_CACHED_PER_M = 0.07
PRICE_OUTPUT_PER_M = 1.10


def _parse_trace(log_path: Path) -> dict[str, Any]:
    """从单任务的 .jsonl 轨迹日志中提取耗时、步数、Token 与护栏统计。"""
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
            stats["llm_duration_ms"] += float(evt.get("latency_ms", 0.0))
        elif etype == "tool_result":
            stats["tool_duration_ms"] += float(evt.get("duration_ms", 0.0))
            if evt.get("is_error"):
                stats["tool_errors"] += 1
        elif etype == "loop_guard":
            stats["loop_guards"] += 1
        elif etype == "run_end":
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

    # 1. 输出标准 patches.json
    patches_out = ROOT_DIR / "patches.json"
    patches_out.write_text(json.dumps(patches_bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 2. 计算整体 Baseline 汇总指标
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

    # 3. 打印终端成绩单
    print("\n================ Mads-Loop Baseline 成绩单 ================")
    header = f"{'instance_id':18s} | {'pass':5s} | {'status':17s} | {'steps':5s} | {'tokens':8s} | {'cost($)':8s} | {'time(s)':7s} | {'err':3s}"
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
        f"Pass Rate: {passed_cnt}/{n} ({summary['pass_rate']*100:.1f}%) | "
        f"Total Tokens: {summary['total_tokens']} | "
        f"Total Cost: ${summary['total_cost_usd']:.4f} | "
        f"Avg Steps: {summary['avg_steps']} | "
        f"Avg Latency: {summary['avg_latency_s']}s"
    )
    print(f"[Saved] patches.json -> {patches_out}")
    print(f"[Saved] baseline_summary.json -> {summary_out}")


if __name__ == "__main__":
    main()
```

---

## 5. 编写批量评测总脚本（`run_all.sh`）

在 `assignment2/run_all.sh` 中写入：

```bash
#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
TASK_FILE="$ROOT_DIR/eval/agent_task_input.json"

# 读取所有 instance_id 列表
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
```

---

## 6. 端到端实测：单题验证 → 全量跑出 Baseline

### 6.1 先跑单题验证 `run_task.sh`

```bash
cd assignment2
./run_task.sh mini_stats_01
```

检查 3 份产出是否齐全：
- `cat eval/patches/mini_stats_01.patch`（应能看到干净的 `stats.py` diff）
- `cat eval/results/mini_stats_01.json`（应看到 `"passed": true`）
- `ls -lh madsLoop_logs/mini_stats_01.jsonl`（应有完整 JSONL 日志）

### 6.2 跑全量评测并备份 Baseline 快照

```bash
./run_all.sh
```

跑完后立刻把这份初始成绩单备份为 `v0` 基线（后续 Step 4 改动 Harness 后用来做严格 A/B 对比）：

```bash
cp eval/baseline_summary.json eval/baseline_v0.json
```

---

## 7. 常见坑点排查

- **重跑同一任务时 `madsLoop_logs/<id>.jsonl` 越来越大、统计翻倍**：因为 `TraceLogger` 是追加模式（`"a"`），所以 `run_task.sh` 开头必须先 `rm -f "$LOG_FILE"` 清理旧日志。
- **Agent 改了测试文件导致“假通过”**：检查 `agent_task_input.json` 中每道题是否都列出了 `test_files`，确保 `run_task.sh` 在跑 `test_cmd` 前执行了 `git checkout -- "${TFILES[@]}"`。
- **Agent 新建了文件但 `git diff` 里看不到**：`git diff` 默认只导出已跟踪文件的修改；如果你的题目要求 Agent 新建文件，可在导出 Patch 前先执行 `git add -N .` 再 `git diff`。
- **权限拒绝（`Permission denied: ./run_task.sh`）**：执行 `chmod +x run_task.sh run_all.sh`。

---

## 8. Step 3 完成自检清单

- [ ] `eval/agent_task_input.json` 与对应的本地基准 Git 仓库已建立且初始状态测试均为失败（红灯）
- [ ] `./run_task.sh <instance_id>` 能在干净隔离工作区中运行 `madsLoop`，导出 `git diff` Patch，并在还原测试文件后自动判分
- [ ] `./run_all.sh` 能无中断跑完全部任务，自动生成 `patches.json` 与 `eval/baseline_summary.json`
- [ ] 终端清晰输出了每道题的 `Pass/Fail`、`status`、`steps`、`tokens`、`cost($)`、`latency(s)` 及整体 `Pass Rate`
- [ ] 已将初始成绩单备份为 `eval/baseline_v0.json`，为 Step 4 的日志归因与 Harness 迭代做好对照基准

> **下一步（Step 4 预告）**：逐条拆解 `eval/baseline_v0.json` 与 `madsLoop_logs/*.jsonl` 中的失败案例，区分“Harness 缺陷”与“任务本身不可解”，针对性改进工具/Prompt/循环，将至少 2 道失败题修成通过（产出 `solved_after_change.json`、`unsolved.json` 与最终 `writeup.md`）。
