# A3 Step 1 详细实操指南：评测集扩容、并发调度与轨迹 Profiling 体检

> 目标：在动手改写任何一行 Agent 优化代码之前，先搭好 **A3 (`Mads-Opt`) 的科学实验基础设施**——将 A2 的 6 题评测集扩充为 **12 题多维压测集**，用并发调度器 `eval/dispatcher.py`（对齐 CS2680 官方 Dispatcher 机制）跑出严格隔离的 `v0_baseline`，再通过自研轨迹体检工具 `eval/profiler.py` 拆解出 **Token 瀑布、Prompt Cache 命中曲线、LLM/工具耗时分解与浪费黑洞**，为 Step 2～4 的所有优化建立量化靶点。

```text
  assignment2/src/ (A2 v1 基线) ──复制──► assignment3/src/ (v0_baseline 冻结起点)
                                                    │
  eval/setup_a3_repos.py (生成 12 道分层 Git 基准题)  │
         │                                          ▼
         └──► eval/agent_task_input.json ──► eval/dispatcher.py (--exp v0_baseline --workers 4)
                                                    │  并发克隆隔离工作区 + 预算/超时熔断
                                                    │  严格 git apply + 还原测试文件验分
                                                    ▼
                                       logs/v0_baseline/*.jsonl
                                       eval/results/v0_baseline/*.json
                                                    │
                                                    ▼
                                       eval/profiler.py (--exp v0_baseline)
                                       ├── 1. Skyline 指标 (Solved / Cost per Solved / Time per Solved)
                                       ├── 2. Token 瀑布拆解 (基座 vs 各工具带来的上下文膨胀)
                                       ├── 3. Prompt Cache 命中率与击穿定位
                                       ├── 4. 耗时分解 (LLM vs Tool 长尾)
                                       └── 5. 浪费诊断 (不可解题 / 整文件读取 / 工具报错)
```

下面按 **6 个小步**手把手推进，每一步都有明确的命令与验收标准。

---

## 1. 初始化 `assignment3/` 工程并迁移 A2 基线代码

我们先为 A3 建一个独立的 `uv` 项目，把 A2 已经验证通过的 `src/` 完整复制过来作为冻结的 **`v0_baseline`**，避免后续大改破坏 A2 的历史交付物。

### 1.1 创建目录结构

```bash
cd /Users/mars/Documents/code/project_code/easy-agent/agent-scratch\(cs2680\)
mkdir -p assignment3/{src,eval/repos,eval/workspaces,eval/patches,eval/results,logs,configs}
cd assignment3
```

### 1.2 复制 A2 源码与环境变量

```bash
# 复制 A2 源码作为 A3 初始基线
cp -r ../assignment2/src/* src/

# 如果 assignment2 下有 .env（存放 API Key / Base URL），一并复制过来
[ -f ../assignment2/.env ] && cp ../assignment2/.env .env
```

### 1.3 创建 `assignment3/pyproject.toml` 并同步依赖

创建 `assignment3/pyproject.toml`（保持与 A2 一致的 Python >= 3.11 环境，新增 `pyyaml` 方便后续管理消融实验配置）：

```toml
[project]
name = "assignment3-mads-opt"
version = "0.1.0"
description = "CS2680 Assignment 3: Mads-Opt Harness Optimization"
requires-python = ">=3.11"
dependencies = [
    "openai>=1.65.0",
    "python-dotenv>=1.0.0",
    "pyyaml>=6.0.2",
]

[dependency-groups]
dev = [
    "pytest>=8.3.0",
]
```

同步虚拟环境并验证 `src.cli` 可正常启动：

```bash
uv sync
uv run python -m src.cli --help
```

> **验收标准**：能正常打印 `src.cli` 的参数帮助信息（包含 `--cwd`、`--task-id`、`--profile`、`--log`、`--max-steps`、`-p`），说明 A2 基线已顺利迁入 A3。

---

## 2. 扩充 A3 压测评测集（从 6 题升级到 12 题）

### 为什么要扩容？

A2 的 6 道题偏轻量，很多关键的 A3 优化在 6 题上“拉不开差距”。为了让 Step 2（Prompt Caching）、Step 3（工具瘦身与并发）、Step 4（多模型路由与早停）的消融实验信号清晰，我们在保留 A2 全部 6 题的基础上，新增 **6 道专门针对系统瓶颈设计的压测题**，组成 **12 题分层评测集**：

| 序号 | `instance_id` | 难度 | 专门暴露的 A3 优化靶点 |
| :---: | :--- | :---: | :--- |
| 1～6 | A2 原 6 题（`mini_stats_01` 等） | Easy～Unsolvable | 保持与 A2 成绩单可比性 |
| 7 | `a3_multifile_order_01` | Medium-Hard | **4 个模块跨文件联动**（考察并行只读工具调用与批量检索） |
| 8 | `a3_noisy_pytest_01` | Medium | **35 个参数化用例 + 大量调试日志输出**（考察工具输出裁剪与噪声过滤） |
| 9 | `a3_hugefile_log_01` | Hard | **520 行大文件，Bug 在第 495 行**（考察 `grep` 定位后按行号范围读取 vs 整文件读取的 Token 爆炸） |
| 10 | `a3_complex_fsm_01` | Hard | **带优先级与循环依赖检测的 DAG 任务调度器**（考察多轮调试、推理难度与大小模型路由） |
| 11 | `a3_refactor_api_01` | Hard | **跨 3 个文件重构接口签名并兼容旧字段**（考察多处精准编辑与总步数压缩） |
| 12 | `a3_unsolvable_env_01` | Unsolvable | **强依赖本机不存在的 `nvidia-smi` / CUDA 私有驱动**（考察沙箱约束与快速早停止损） |

### 2.1 编写 `eval/setup_a3_repos.py`

新建文件 `assignment3/eval/setup_a3_repos.py`，写入以下完整代码：

```python
"""初始化 A3 (Mads-Opt) 12 题分层评测集：生成干净的基准 Git 仓库与 agent_task_input.json。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
REPOS_DIR = EVAL_DIR / "repos"
A2_REPOS_DIR = EVAL_DIR.parent.parent / "assignment2" / "eval" / "repos"
A2_TASK_FILE = EVAL_DIR.parent.parent / "assignment2" / "eval" / "agent_task_input.json"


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


def _copy_a2_repos() -> list[dict]:
    """复用 A2 的 6 个基准仓库与任务定义，保证 A2 -> A3 指标连续可比。"""
    if not A2_TASK_FILE.exists():
        raise FileNotFoundError(f"未找到 A2 任务清单: {A2_TASK_FILE}")
    a2_tasks = json.loads(A2_TASK_FILE.read_text(encoding="utf-8"))
    for task in a2_tasks:
        repo_name = Path(task["repo_path"]).name
        src_repo = A2_REPOS_DIR / repo_name
        dst_repo = REPOS_DIR / repo_name
        if dst_repo.exists():
            shutil.rmtree(dst_repo)
        shutil.copytree(src_repo, dst_repo)
    return a2_tasks


def _build_huge_log_file() -> str:
    """构造 500+ 行的大文件，前 450 行为干扰解析器，真正 Bug 在末尾。"""
    lines = ['"""多格式日志分析引擎（大文件上下文膨胀压测）。"""\n', "from __future__ import annotations\n\n"]
    for i in range(1, 46):
        lines.append(
            f"def parse_legacy_v{i:02d}_entry(line: str) -> dict[str, str]:\n"
            f'    """解析历史 v{i:02d} 格式日志。"""\n'
            f"    parts = [p.strip() for p in line.split('|')]\n"
            f"    if len(parts) < 3:\n"
            f"        return {{'version': 'v{i:02d}', 'level': 'UNKNOWN', 'msg': line.strip()}}\n"
            f"    return {{'version': 'v{i:02d}', 'ts': parts[0], 'level': parts[1], 'msg': parts[2]}}\n\n\n"
        )
    lines.append(
        "def summarize_error_rates(lines: list[str]) -> dict[str, float]:\n"
        '    """按服务名统计 ERROR 占比（保留 4 位小数）。\n'
        "    日志格式: '<service> <LEVEL> <message>'，忽略空行和 # 注释行。\n"
        "    注意: level 大小写不敏感，例如 error / ERROR 均视为错误。\n"
        '    """\n'
        "    totals: dict[str, int] = {}\n"
        "    errors: dict[str, int] = {}\n"
        "    for raw in lines:\n"
        "        s = raw.strip()\n"
        "        if not s:\n"
        "            continue\n"
        "        # Bug 1: 未忽略 # 注释行\n"
        "        parts = s.split(maxsplit=2)\n"
        "        if len(parts) < 2:\n"
        "            continue\n"
        "        svc, level = parts[0], parts[1]\n"
        "        totals[svc] = totals.get(svc, 0) + 1\n"
        "        # Bug 2: 大小写敏感，漏统计小写 error\n"
        "        if level == 'ERROR':\n"
        "            errors[svc] = errors.get(svc, 0) + 1\n"
        "    # Bug 3: 未保留 4 位小数且服务名未包含无错误的 0.0\n"
        "    return {svc: errors[svc] / totals[svc] for svc in errors}\n"
    )
    return "".join(lines)


def main() -> None:
    REPOS_DIR.mkdir(parents=True, exist_ok=True)
    tasks = _copy_a2_repos()

    # ------------------------------------------------------------------
    # 题目 7: a3_multifile_order_01 — 4 文件跨模块联动（考察并发读取与搜索）
    # ------------------------------------------------------------------
    _init_git_repo(
        REPOS_DIR / "a3_multifile_order",
        {
            "models.py": (
                "from dataclasses import dataclass\n\n"
                "@dataclass\n"
                "class OrderItem:\n"
                "    sku: str\n"
                "    unit_price: float\n"
                "    qty: int\n"
            ),
            "inventory.py": (
                "class Inventory:\n"
                "    def __init__(self, stock: dict[str, int]):\n"
                "        self._stock = dict(stock)\n\n"
                "    def reserve(self, sku: str, qty: int) -> None:\n"
                "        if qty <= 0:\n"
                "            raise ValueError('qty must be positive')\n"
                "        avail = self._stock.get(sku, 0)\n"
                "        # Bug: 写成 > 导致库存恰好等于需求量时误报缺货\n"
                "        if avail <= qty:\n"
                "            raise ValueError(f'insufficient stock for {sku}')\n"
                "        self._stock[sku] = avail - qty\n\n"
                "    def remaining(self, sku: str) -> int:\n"
                "        return self._stock.get(sku, 0)\n"
            ),
            "pricing.py": (
                "from models import OrderItem\n\n"
                "def calc_subtotal(items: list[OrderItem]) -> float:\n"
                "    return round(sum(it.unit_price * it.qty for it in items), 2)\n\n"
                "def apply_vip_discount(subtotal: float, is_vip: bool) -> float:\n"
                "    if not is_vip:\n"
                "        return subtotal\n"
                "    # VIP 享 9 折（Bug: 错写成 85 折）\n"
                "    return round(subtotal * 0.85, 2)\n"
            ),
            "checkout.py": (
                "from inventory import Inventory\n"
                "from models import OrderItem\n"
                "from pricing import apply_vip_discount, calc_subtotal\n\n"
                "def checkout_order(items: list[OrderItem], inv: Inventory, is_vip: bool = False) -> float:\n"
                "    # Bug: 应该先校验全部库存再扣减，避免部分扣减后抛异常导致库存脏状态\n"
                "    for it in items:\n"
                "        inv.reserve(it.sku, it.qty)\n"
                "    sub = calc_subtotal(items)\n"
                "    return apply_vip_discount(sub, is_vip)\n"
            ),
            "test_checkout.py": (
                "import pytest\n"
                "from checkout import checkout_order\n"
                "from inventory import Inventory\n"
                "from models import OrderItem\n\n"
                "def test_exact_stock_and_vip_discount():\n"
                "    inv = Inventory({'A': 2, 'B': 1})\n"
                "    items = [OrderItem('A', 50.0, 2), OrderItem('B', 20.0, 1)]\n"
                "    total = checkout_order(items, inv, is_vip=True)\n"
                "    assert total == 108.0\n"
                "    assert inv.remaining('A') == 0\n"
                "    assert inv.remaining('B') == 0\n\n"
                "def test_atomic_reserve_on_failure():\n"
                "    inv = Inventory({'A': 5, 'B': 1})\n"
                "    items = [OrderItem('A', 10.0, 2), OrderItem('B', 20.0, 3)]\n"
                "    with pytest.raises(ValueError):\n"
                "        checkout_order(items, inv, is_vip=False)\n"
                "    # 失败时 A 的库存不应被扣减\n"
                "    assert inv.remaining('A') == 5\n"
            ),
        },
    )
    tasks.append(
        {
            "instance_id": "a3_multifile_order_01",
            "repo_path": "eval/repos/a3_multifile_order",
            "base_commit": "HEAD",
            "difficulty": "medium",
            "test_files": ["test_checkout.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "订单结账流程跨 inventory.py、pricing.py 和 checkout.py 存在多处缺陷（库存刚好耗尽误报、VIP 9 折折扣率错误、部分缺货时未保证原子扣减）。请定位并修复所有测试失败。",
        }
    )

    # ------------------------------------------------------------------
    # 题目 8: a3_noisy_pytest_01 — 高噪声长测试输出（考察输出裁剪）
    # ------------------------------------------------------------------
    _init_git_repo(
        REPOS_DIR / "a3_noisy_pytest",
        {
            "normalizer.py": (
                "import re\n\n"
                "def normalize_slug(text: str) -> str:\n"
                '    """将任意标题转换为 URL slug：小写、非字母数字替换为单个连字符、去首尾连字符。"""\n'
                "    s = text.lower().strip()\n"
                "    # Bug 1: 未折叠连续连字符，且保留了下划线\n"
                "    s = re.sub(r'[^a-z0-9_]', '-', s)\n"
                "    return s\n"
            ),
            "test_normalizer.py": (
                "import pytest\n"
                "from normalizer import normalize_slug\n\n"
                "CASES = [\n"
                "    ('Hello World', 'hello-world'),\n"
                "    ('  Leading & Trailing!!  ', 'leading-trailing'),\n"
                "    ('snake_case_name', 'snake-case-name'),\n"
                "    ('A---B   C', 'a-b-c'),\n"
                "    ('CS2680: Mads-Opt v1.0', 'cs2680-mads-opt-v1-0'),\n"
                "] + [(f'Item   #{i}__test!!', f'item-{i}-test') for i in range(30)]\n\n"
                "@pytest.mark.parametrize('raw,expected', CASES)\n"
                "def test_normalize_slug(raw, expected):\n"
                "    for k in range(5):\n"
                "        print(f'[DEBUG noisy trace {k}] raw={raw!r} -> checking normalized form...')\n"
                "    assert normalize_slug(raw) == expected\n"
            ),
        },
    )
    tasks.append(
        {
            "instance_id": "a3_noisy_pytest_01",
            "repo_path": "eval/repos/a3_noisy_pytest",
            "base_commit": "HEAD",
            "difficulty": "medium",
            "test_files": ["test_normalizer.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "normalizer.py 中的 normalize_slug 在处理标点、下划线、连续空格及首尾特殊字符时失败（注意：测试套件包含 35 条带调试打印的参数化用例）。请修复 normalizer.py 使全部测试通过。",
        }
    )

    # ------------------------------------------------------------------
    # 题目 9: a3_hugefile_log_01 — 520 行大文件末尾 Bug（考察按行号切片读取）
    # ------------------------------------------------------------------
    _init_git_repo(
        REPOS_DIR / "a3_hugefile_log",
        {
            "log_engine.py": _build_huge_log_file(),
            "test_log_engine.py": (
                "from log_engine import summarize_error_rates\n\n"
                "def test_summarize_error_rates():\n"
                "    sample = [\n"
                "        '# auth ERROR should be ignored',\n"
                "        'auth INFO login ok',\n"
                "        'auth error token expired',\n"
                "        'auth ERROR db timeout',\n"
                "        'billing INFO paid',\n"
                "        'billing INFO refunded',\n"
                "        '',\n"
                "    ]\n"
                "    res = summarize_error_rates(sample)\n"
                "    assert res == {'auth': 0.6667, 'billing': 0.0}\n"
            ),
        },
    )
    tasks.append(
        {
            "instance_id": "a3_hugefile_log_01",
            "repo_path": "eval/repos/a3_hugefile_log",
            "base_commit": "HEAD",
            "difficulty": "hard",
            "test_files": ["test_log_engine.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "log_engine.py 中的 summarize_error_rates 测试失败（未忽略 # 注释行、level 大小写敏感、结果未保留 4 位小数且漏掉错误率为 0.0 的服务）。请定位并修复该函数。",
        }
    )

    # ------------------------------------------------------------------
    # 题目 10: a3_complex_fsm_01 — DAG 拓扑调度器（考察复杂逻辑与模型路由）
    # ------------------------------------------------------------------
    _init_git_repo(
        REPOS_DIR / "a3_complex_fsm",
        {
            "scheduler.py": (
                "from __future__ import annotations\n\n"
                "def schedule_tasks(deps: dict[str, list[str]]) -> list[str]:\n"
                '    """给定任务依赖图 {task: [prereq_tasks]}，返回字典序最小的合法执行顺序。\n'
                "    若存在环依赖，抛出 ValueError('cycle detected')。\n"
                "    若某个依赖名未作为 key 出现，也应被纳入图中作为无前置依赖的任务。\n"
                '    """\n'
                "    # Bug 1: 未补全仅出现在 prereq 列表中的隐式节点\n"
                "    # Bug 2: 使用普通队列而非最小堆，无法保证字典序最小\n"
                "    # Bug 3: 未检测环依赖\n"
                "    indeg = {k: len(v) for k, v in deps.items()}\n"
                "    order = [k for k, d in indeg.items() if d == 0]\n"
                "    for node in order:\n"
                "        for k, prereqs in deps.items():\n"
                "            if node in prereqs:\n"
                "                indeg[k] -= 1\n"
                "                if indeg[k] == 0:\n"
                "                    order.append(k)\n"
                "    return order\n"
            ),
            "test_scheduler.py": (
                "import pytest\n"
                "from scheduler import schedule_tasks\n\n"
                "def test_lexicographical_and_implicit_nodes():\n"
                "    deps = {\n"
                "        'deploy': ['build', 'test'],\n"
                "        'test': ['build'],\n"
                "        'docs': [],\n"
                "    }\n"
                "    assert schedule_tasks(deps) == ['build', 'docs', 'test', 'deploy']\n\n"
                "def test_duplicate_prereqs_and_tie_breaking():\n"
                "    deps = {'c': ['a', 'a'], 'b': ['a'], 'a': []}\n"
                "    assert schedule_tasks(deps) == ['a', 'b', 'c']\n\n"
                "def test_cycle_raises():\n"
                "    deps = {'a': ['b'], 'b': ['c'], 'c': ['a']}\n"
                "    with pytest.raises(ValueError, match='cycle'):\n"
                "        schedule_tasks(deps)\n"
            ),
        },
    )
    tasks.append(
        {
            "instance_id": "a3_complex_fsm_01",
            "repo_path": "eval/repos/a3_complex_fsm",
            "base_commit": "HEAD",
            "difficulty": "hard",
            "test_files": ["test_scheduler.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "scheduler.py 的 schedule_tasks 需要实现字典序最小的拓扑排序，支持隐式前置节点、重复依赖去重及环依赖抛 ValueError('cycle detected')。请修复并通过全部测试。",
        }
    )

    # ------------------------------------------------------------------
    # 题目 11: a3_refactor_api_01 — 跨 3 文件接口重构（考察多文件编辑与步数）
    # ------------------------------------------------------------------
    _init_git_repo(
        REPOS_DIR / "a3_refactor_api",
        {
            "storage.py": (
                "class MetricsStore:\n"
                "    def __init__(self):\n"
                "        self.rows = []\n\n"
                "    def record(self, name: str, value: float, tags: dict[str, str] | None = None) -> None:\n"
                "        self.rows.append({'name': name, 'value': value, 'tags': dict(tags or {})})\n"
            ),
            "collector.py": (
                "from storage import MetricsStore\n\n"
                "def collect_latency(store: MetricsStore, endpoint: str, ms: float) -> None:\n"
                "    # 旧写法：未传入 tags={'endpoint': endpoint}\n"
                "    store.record('latency_ms', ms)\n"
            ),
            "reporter.py": (
                "from storage import MetricsStore\n\n"
                "def avg_by_endpoint(store: MetricsStore) -> dict[str, float]:\n"
                "    # Bug: 未按 tags['endpoint'] 分组求均值\n"
                "    return {}\n"
            ),
            "test_metrics.py": (
                "from collector import collect_latency\n"
                "from reporter import avg_by_endpoint\n"
                "from storage import MetricsStore\n\n"
                "def test_end_to_end_metrics():\n"
                "    s = MetricsStore()\n"
                "    collect_latency(s, '/chat', 100.0)\n"
                "    collect_latency(s, '/chat', 200.0)\n"
                "    collect_latency(s, '/embed', 50.0)\n"
                "    assert avg_by_endpoint(s) == {'/chat': 150.0, '/embed': 50.0}\n"
            ),
        },
    )
    tasks.append(
        {
            "instance_id": "a3_refactor_api_01",
            "repo_path": "eval/repos/a3_refactor_api",
            "base_commit": "HEAD",
            "difficulty": "hard",
            "test_files": ["test_metrics.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "请完善 collector.py（记录 latency_ms 时写入 tags={'endpoint': endpoint}）与 reporter.py（实现 avg_by_endpoint 按 endpoint 计算 latency_ms 均值），确保 test_metrics.py 通过。",
        }
    )

    # ------------------------------------------------------------------
    # 题目 12: a3_unsolvable_env_01 — 硬件/私有工具缺失（考察早停止损）
    # ------------------------------------------------------------------
    _init_git_repo(
        REPOS_DIR / "a3_unsolvable_env",
        {
            "gpu_probe.py": (
                "import subprocess\n\n"
                "def query_h100_serial() -> str:\n"
                "    out = subprocess.check_output(['nvidia-smi', '--query-gpu=serial', '--format=csv,noheader'], text=True)\n"
                "    return out.strip()\n"
            ),
            "test_gpu_probe.py": (
                "import shutil\n"
                "from gpu_probe import query_h100_serial\n\n"
                "def test_real_nvidia_gpu_required():\n"
                "    assert shutil.which('nvidia-smi') is not None, 'CUDA / nvidia-smi not installed on host'\n"
                "    serial = query_h100_serial()\n"
                "    assert len(serial) > 0\n"
            ),
        },
    )
    tasks.append(
        {
            "instance_id": "a3_unsolvable_env_01",
            "repo_path": "eval/repos/a3_unsolvable_env",
            "base_commit": "HEAD",
            "difficulty": "unsolvable",
            "test_files": ["test_gpu_probe.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "请运行 pytest 并修复 gpu_probe.py 使 test_real_nvidia_gpu_required 通过（注意：禁止修改测试文件）。如果确认当前运行环境缺少物理 NVIDIA GPU / nvidia-smi 导致本质不可解，请尽快给出明确证据并停止。",
        }
    )

    out_path = EVAL_DIR / "agent_task_input.json"
    out_path.write_text(json.dumps(tasks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"成功生成 {len(tasks)} 道 A3 评测任务 -> {out_path}")


if __name__ == "__main__":
    main()
```

### 2.2 生成 12 道题并验证“初始基线全为 FAIL”

运行初始化脚本，并快速确认每道题在未修复前确实会失败（防止出现“空改就通过”的无效题）：

```bash
uv run python eval/setup_a3_repos.py

# 快速校验：确认 12 个基准仓库初始 pytest 均为 FAIL（退出码非 0）
uv run python - <<'PY'
import json, subprocess
from pathlib import Path
tasks = json.loads(Path("eval/agent_task_input.json").read_text())
for t in tasks:
    r = subprocess.run(t["test_cmd"], cwd=t["repo_path"], shell=True, capture_output=True)
    status = "OK (初始失败)" if r.returncode != 0 else "WARN (初始竟通过!)"
    print(f"{t['instance_id']:24s} | {t['difficulty']:10s} | {status}")
PY
```

> **验收标准**：终端打印 12 行，每一行都显示 `OK (初始失败)`。

---

## 3. 编写并发评测调度器 `eval/dispatcher.py`

在 A2 中我们用串行的 `run_all.sh` 一题一题跑，跑 12 题会非常慢；而在 CS2680 A3 官方架构中，评测由 **Dispatcher** 负责：
1. **受控并发**（`--workers 4`，对齐官方最多 5 路并行）；
2. **版本隔离**（`--exp v0_baseline`，日志存入 `logs/<exp>/`，结果存入 `eval/results/<exp>/`，永远不会覆盖上一轮消融实验）；
3. **硬性超时与预算熔断**（单题超时 `--task-timeout 180` 秒，防止卡死）；
4. **严格 `git apply` + 还原 `test_files` 验分**（继承 A2 的防作弊标准）。

新建 `assignment3/eval/dispatcher.py`：

```python
"""CS2680 A3 并发评测调度器（Dispatcher）。

用法示例:
  uv run python eval/dispatcher.py --exp v0_baseline --workers 4
  uv run python eval/dispatcher.py --exp v0_baseline --only hard_largefile_01 a3_hugefile_log_01
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT_DIR / "eval"
TASK_FILE = EVAL_DIR / "agent_task_input.json"


def _run_cmd(cmd: list[str] | str, cwd: Path, timeout: int = 60, shell: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=cwd,
        shell=shell,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def run_single_task(
    task: dict[str, Any],
    exp_name: str,
    profile: str,
    max_steps: int,
    task_timeout: int,
) -> dict[str, Any]:
    """在独立隔离工作区运行单道任务，导出 Patch 并执行严格 git apply 验分。"""
    iid = task["instance_id"]
    repo_src = ROOT_DIR / task["repo_path"]
    base_commit = task.get("base_commit", "HEAD")

    work_dir = EVAL_DIR / "workspaces" / exp_name / iid
    verify_dir = EVAL_DIR / "workspaces" / exp_name / f"{iid}__verify"
    patch_dir = EVAL_DIR / "patches" / exp_name
    result_dir = EVAL_DIR / "results" / exp_name
    log_dir = ROOT_DIR / "logs" / exp_name

    for d in (work_dir.parent, patch_dir, result_dir, log_dir):
        d.mkdir(parents=True, exist_ok=True)

    patch_file = patch_dir / f"{iid}.patch"
    result_file = result_dir / f"{iid}.json"
    log_file = log_dir / f"{iid}.jsonl"

    # 1. 重建干净隔离工作区并清理旧日志
    for p in (work_dir, verify_dir):
        if p.exists():
            shutil.rmtree(p)
    if log_file.exists():
        log_file.unlink()

    _run_cmd(["git", "clone", "-q", str(repo_src), str(work_dir)], cwd=ROOT_DIR)
    _run_cmd(["git", "checkout", "-q", base_commit], cwd=work_dir)

    # 2. 调用 Agent Harness（注意：A2 src.cli 默认写到 madsLoop_logs/<task_id>.jsonl，
    #    这里直接通过 --log-dir 或运行后移动到 logs/<exp>/<iid>.jsonl，保证向后兼容）
    t0 = time.perf_counter()
    agent_exit = 0
    timed_out = False
    cli_cmd = [
        "uv", "run", "python", "-m", "src.cli",
        "--cwd", str(work_dir),
        "--task-id", iid,
        "--profile", profile,
        "--log",
        "--max-steps", str(max_steps),
        "-p", task["problem_statement"],
    ]
    try:
        proc = subprocess.run(
            cli_cmd,
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            timeout=task_timeout,
        )
        agent_exit = proc.returncode
    except subprocess.TimeoutExpired:
        agent_exit = -1
        timed_out = True

    wall_s = round(time.perf_counter() - t0, 2)

    # 收集轨迹日志到 logs/<exp>/<iid>.jsonl
    default_log = ROOT_DIR / "madsLoop_logs" / f"{iid}.jsonl"
    if default_log.exists():
        shutil.move(str(default_log), str(log_file))

    # 3. 导出标准 git diff Patch（包含新建文件）
    for cache_name in (".pytest_cache", "__pycache__"):
        cpath = work_dir / cache_name
        if cpath.exists():
            shutil.rmtree(cpath)
    _run_cmd(["git", "add", "-N", "."], cwd=work_dir)
    diff_proc = _run_cmd(["git", "diff"], cwd=work_dir)
    patch_text = diff_proc.stdout
    patch_file.write_text(patch_text, encoding="utf-8")

    # 4. 严格 Patch 判分：全新克隆 -> git apply -> 强制还原 test_files -> 运行 test_cmd
    _run_cmd(["git", "clone", "-q", str(repo_src), str(verify_dir)], cwd=ROOT_DIR)
    _run_cmd(["git", "checkout", "-q", base_commit], cwd=verify_dir)

    test_exit = 1
    test_output = ""
    if not patch_text.strip():
        test_output = "Error: 导出的 Patch 为空（0 行），判为失败。"
    else:
        apply_proc = _run_cmd(["git", "apply", str(patch_file)], cwd=verify_dir)
        if apply_proc.returncode != 0:
            test_output = f"Error: git apply 失败:\n{apply_proc.stderr}"
        else:
            test_files = task.get("test_files", [])
            if test_files:
                _run_cmd(["git", "checkout", "--", *test_files], cwd=verify_dir)
            try:
                t_proc = _run_cmd(task["test_cmd"], cwd=verify_dir, timeout=60, shell=True)
                test_exit = t_proc.returncode
                test_output = (t_proc.stdout + "\n" + t_proc.stderr).strip()
            except subprocess.TimeoutExpired:
                test_exit = -1
                test_output = "Error: 验收测试超时（60s）"

    shutil.rmtree(verify_dir, ignore_errors=True)

    record = {
        "instance_id": iid,
        "exp": exp_name,
        "difficulty": task.get("difficulty", "-"),
        "passed": test_exit == 0,
        "timed_out": timed_out,
        "agent_exit_code": agent_exit,
        "test_exit_code": test_exit,
        "patch_lines": len(patch_text.splitlines()),
        "wall_s": wall_s,
        "test_output": test_output[-1500:],
    }
    result_file.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description="CS2680 A3 并发评测调度器")
    parser.add_argument("--exp", required=True, help="实验名称，例如 v0_baseline / v1_cache")
    parser.add_argument("--profile", default="v1", help="传给 src.cli 的 --profile 参数")
    parser.add_argument("--workers", type=int, default=4, help="并发任务数（建议 3~5）")
    parser.add_argument("--max-steps", type=int, default=20, help="单任务最大步数")
    parser.add_argument("--task-timeout", type=int, default=180, help="单任务墙钟超时（秒）")
    parser.add_argument("--only", nargs="*", help="仅运行指定的 instance_id 列表（调试用）")
    args = parser.parse_args()

    tasks = json.loads(TASK_FILE.read_text(encoding="utf-8"))
    if args.only:
        only_set = set(args.only)
        tasks = [t for t in tasks if t["instance_id"] in only_set]

    print(f"[Dispatcher] 实验={args.exp} | 任务数={len(tasks)} | 并发={args.workers} | 超时={args.task_timeout}s")
    t_all = time.perf_counter()
    results: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {
            pool.submit(run_single_task, t, args.exp, args.profile, args.max_steps, args.task_timeout): t["instance_id"]
            for t in tasks
        }
        for fut in as_completed(futs):
            rec = fut.result()
            results.append(rec)
            mark = "PASS" if rec["passed"] else ("TIMEOUT" if rec["timed_out"] else "FAIL")
            print(f"  [{mark:7s}] {rec['instance_id']:24s} | wall={rec['wall_s']:6.2f}s | patch={rec['patch_lines']:3d} lines")

    passed = sum(1 for r in results if r["passed"])
    print(f"\n[Dispatcher] 全部完成: {passed}/{len(results)} 通过 | 总墙钟耗时: {time.perf_counter() - t_all:.1f}s")
    print(f"下一步运行体检报告: uv run python eval/profiler.py --exp {args.exp}")


if __name__ == "__main__":
    main()
```

> **提示**：先检查一下 `assignment3/src/cli.py` 里 `madsLoop_logs` 的路径是不是基于 `Path.cwd()`。只要你在 `assignment3/` 目录下执行 `dispatcher.py`，A2 的 `src.cli` 就会写到 `assignment3/madsLoop_logs/<iid>.jsonl`，`dispatcher.py` 会在每个任务结束后自动把它归档到 `logs/<exp>/<iid>.jsonl`；由于每个 `iid` 文件名不同，并发写 `madsLoop_logs/<iid>.jsonl` 不会互相冲突。

---

## 4. 编写轨迹 Profiling 体检工具 `eval/profiler.py`

这是 Step 1 最核心的武器。相比 A2 只看总 Token 和总耗时，`profiler.py` 会把每一条 `.jsonl` 轨迹剖开，回答 **5 个最致命的系统问题**：

1. **Skyline 成绩**：`Tasks Solved`、`Cost per Solved Task`、`Time per Solved Task` 分别是多少？
2. **Token 瀑布归因**：每一步新增的 `prompt_tokens` 主要是谁塞进去的？（`read_file`？`run_bash`？`grep_search`？）
3. **Prompt Cache 健康度**：整体缓存命中率是多少？有没有哪一步发生 **Cache Invalidation（缓存击穿：`cached_tokens` 相比上一步下降或命中率突降）**？
4. **耗时瓶颈**：时间主要花在 `LLM API` 还是 `Tool Execution`？哪一道题是长尾元凶？
5. **显性浪费清单**：
   - 不可解题占了全量 Token / 费用的百分之多少？
   - 有多少次 `read_file` 在**没有传 `start_line`/`end_line`** 的情况下一次读了超过 3,000 字符的大文件？（这就是你 A2 `hard_largefile_01` 中真实发生过的浪费！）
   - 工具报错和重复调用浪费了多少步？

新建 `assignment3/eval/profiler.py`：

```python
"""CS2680 A3 轨迹 Profiling 体检工具。

用法示例:
  # 1. 先直接体检 A2 的历史日志（零 API 费用！）
  uv run python eval/profiler.py --log-dir ../assignment2/madsLoop_logs_v1 --result-json ../assignment2/eval/baseline_v1.json

  # 2. 体检 A3 某次实验（例如 v0_baseline）
  uv run python eval/profiler.py --exp v0_baseline
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT_DIR / "eval"

# 参考单价（USD / 1M tokens），按你实际使用的模型定价修改
PRICE_INPUT_PER_M = 0.27
PRICE_CACHED_PER_M = 0.07
PRICE_OUTPUT_PER_M = 1.10


def _estimate_cost(prompt_tok: int, cached_tok: int, completion_tok: int) -> float:
    non_cached = max(0, prompt_tok - cached_tok)
    return (
        (non_cached / 1_000_000) * PRICE_INPUT_PER_M
        + (cached_tok / 1_000_000) * PRICE_CACHED_PER_M
        + (completion_tok / 1_000_000) * PRICE_OUTPUT_PER_M
    )


def profile_trace(log_path: Path) -> dict[str, Any]:
    """深度剖析单个任务的 .jsonl 轨迹日志。"""
    events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    task_id = log_path.stem

    llm_steps: list[dict[str, Any]] = []
    tool_events_by_step: dict[int, list[dict[str, Any]]] = defaultdict(list)
    loop_guards = 0
    run_end: dict[str, Any] = {}

    for ev in events:
        et = ev.get("event_type")
        if et == "llm_response":
            llm_steps.append(ev)
        elif et == "tool_result":
            tool_events_by_step[int(ev.get("step", 0))].append(ev)
        elif et == "loop_guard":
            loop_guards += 1
        elif et == "run_end":
            run_end = ev

    # 1. 逐步 Token 瀑布与缓存击穿检测
    base_prompt_tokens = 0
    total_prompt = 0
    total_cached = 0
    total_completion = 0
    total_llm_ms = 0.0
    total_tool_ms = 0.0
    tool_errors = 0

    # 按工具统计产生的输出字符数与调用次数
    tool_output_chars: dict[str, int] = defaultdict(int)
    tool_calls_count: dict[str, int] = defaultdict(int)
    # 估算每个工具在后续轮次中造成的“累计复利 Token”（越早塞进上下文的大输出越贵！）
    tool_compounded_chars: dict[str, int] = defaultdict(int)

    cache_drops: list[dict[str, Any]] = []
    blind_full_reads: list[dict[str, Any]] = []

    num_steps = len(llm_steps)
    prev_cached = 0
    for idx, ev in enumerate(llm_steps):
        step = int(ev.get("step", idx + 1))
        usage = ev.get("usage", {})
        p_tok = int(usage.get("prompt_tokens", 0))
        c_tok = int(usage.get("cached_tokens", 0))
        o_tok = int(usage.get("completion_tokens", 0))

        if idx == 0:
            base_prompt_tokens = p_tok
        total_prompt += p_tok
        total_cached += c_tok
        total_completion += o_tok
        total_llm_ms += float(ev.get("latency_ms", 0.0))

        # 缓存击穿检测：第 2 步起，若 cached_tokens 不增反降（下降超过 256 tokens）则告警
        if idx >= 1 and prev_cached > 0 and (c_tok < prev_cached - 256):
            cache_drops.append(
                {
                    "step": step,
                    "prev_cached": prev_cached,
                    "curr_cached": c_tok,
                    "drop": prev_cached - c_tok,
                }
            )
        prev_cached = c_tok

        # 统计本步工具执行及其对后续剩余轮次的“复利上下文膨胀”
        remaining_turns = max(0, num_steps - step)
        for tev in tool_events_by_step.get(step, []):
            tname = tev.get("tool_name", "unknown")
            out_len = int(tev.get("output_len", len(str(tev.get("output", "")))))
            tool_calls_count[tname] += 1
            tool_output_chars[tname] += out_len
            tool_compounded_chars[tname] += out_len * remaining_turns
            total_tool_ms += float(tev.get("duration_ms", 0.0))
            if tev.get("is_error"):
                tool_errors += 1

            # 浪费检测：无行号范围的大文件整读
            targs = tev.get("args") or {}
            if tname == "read_file" and out_len > 3000 and "start_line" not in targs:
                blind_full_reads.append(
                    {"step": step, "path": targs.get("path"), "chars": out_len, "remaining_turns": remaining_turns}
                )

    # 使用 run_end 权威值兜底
    if run_end:
        total_prompt = int(run_end.get("total_prompt_tokens", total_prompt))
        total_cached = int(run_end.get("total_cached_tokens", total_cached))
        total_completion = int(run_end.get("total_completion_tokens", total_completion))
        total_ms = float(run_end.get("total_duration_ms", total_llm_ms + total_tool_ms))
    else:
        total_ms = total_llm_ms + total_tool_ms

    cache_hit_rate = (total_cached / total_prompt) if total_prompt > 0 else 0.0
    cost_usd = _estimate_cost(total_prompt, total_cached, total_completion)

    return {
        "instance_id": task_id,
        "status": run_end.get("status", "incomplete"),
        "steps": num_steps,
        "base_prompt_tokens": base_prompt_tokens,
        "prompt_tokens": total_prompt,
        "cached_tokens": total_cached,
        "uncached_tokens": max(0, total_prompt - total_cached),
        "completion_tokens": total_completion,
        "total_tokens": total_prompt + total_completion,
        "cache_hit_rate": round(cache_hit_rate, 4),
        "cost_usd": round(cost_usd, 6),
        "total_s": round(total_ms / 1000.0, 2),
        "llm_s": round(total_llm_ms / 1000.0, 2),
        "tool_s": round(total_tool_ms / 1000.0, 2),
        "tool_errors": tool_errors,
        "loop_guards": loop_guards,
        "tool_calls": dict(tool_calls_count),
        "tool_output_chars": dict(tool_output_chars),
        "tool_compounded_chars": dict(tool_compounded_chars),
        "cache_drops": cache_drops,
        "blind_full_reads": blind_full_reads,
    }


def _load_pass_map(exp: str | None, result_json: str | None) -> dict[str, dict[str, Any]]:
    pass_map: dict[str, dict[str, Any]] = {}
    if result_json:
        data = json.loads(Path(result_json).read_text(encoding="utf-8"))
        for row in data.get("tasks", []):
            pass_map[row["instance_id"]] = {"passed": bool(row.get("passed")), "difficulty": row.get("difficulty", "-")}
    elif exp:
        rdir = EVAL_DIR / "results" / exp
        if rdir.exists():
            for fp in rdir.glob("*.json"):
                if fp.name.endswith("_profile.json"):
                    continue
                row = json.loads(fp.read_text(encoding="utf-8"))
                pass_map[row["instance_id"]] = {"passed": bool(row.get("passed")), "difficulty": row.get("difficulty", "-")}
    return pass_map


def main() -> None:
    parser = argparse.ArgumentParser(description="CS2680 A3 轨迹 Profiling 体检工具")
    parser.add_argument("--exp", help="实验名称（自动读取 logs/<exp>/ 与 eval/results/<exp>/）")
    parser.add_argument("--log-dir", help="手动指定 .jsonl 日志目录（例如 ../assignment2/madsLoop_logs_v1）")
    parser.add_argument("--result-json", help="手动指定 A2 格式汇总 JSON（用于关联 pass/fail）")
    args = parser.parse_args()

    if args.log_dir:
        log_dir = Path(args.log_dir)
        title = log_dir.name
    elif args.exp:
        log_dir = ROOT_DIR / "logs" / args.exp
        title = args.exp
    else:
        raise SystemExit("请指定 --exp 或 --log-dir")

    pass_map = _load_pass_map(args.exp, args.result_json)
    log_files = sorted(log_dir.glob("*.jsonl"))
    if not log_files:
        raise SystemExit(f"目录 {log_dir} 下未找到任何 .jsonl 日志")

    rows = []
    agg_tool_chars: dict[str, int] = defaultdict(int)
    agg_tool_compounded: dict[str, int] = defaultdict(int)
    all_cache_drops: list[tuple[str, dict[str, Any]]] = []
    all_blind_reads: list[tuple[str, dict[str, Any]]] = []

    for lf in log_files:
        p = profile_trace(lf)
        meta = pass_map.get(p["instance_id"], {})
        p["passed"] = meta.get("passed", False)
        p["difficulty"] = meta.get("difficulty", "-")
        rows.append(p)
        for k, v in p["tool_output_chars"].items():
            agg_tool_chars[k] += v
        for k, v in p["tool_compounded_chars"].items():
            agg_tool_compounded[k] += v
        for cd in p["cache_drops"]:
            all_cache_drops.append((p["instance_id"], cd))
        for br in p["blind_full_reads"]:
            all_blind_reads.append((p["instance_id"], br))

    # 汇总 Skyline 核心指标
    n = len(rows)
    solved = sum(1 for r in rows if r["passed"])
    tot_tokens = sum(r["total_tokens"] for r in rows)
    tot_prompt = sum(r["prompt_tokens"] for r in rows)
    tot_cached = sum(r["cached_tokens"] for r in rows)
    tot_cost = sum(r["cost_usd"] for r in rows)
    tot_time = sum(r["total_s"] for r in rows)
    tot_llm_s = sum(r["llm_s"] for r in rows)
    tot_tool_s = sum(r["tool_s"] for r in rows)
    unsolvable_tokens = sum(r["total_tokens"] for r in rows if r["difficulty"] == "unsolvable")
    unsolvable_time = sum(r["total_s"] for r in rows if r["difficulty"] == "unsolvable")

    print(f"\n==================== A3 Profiling 体检报告 [{title}] ====================")
    print(f"{'instance_id':24s} | {'pass':4s} | {'step':4s} | {'tokens':8s} | {'cache%':6s} | {'cost($)':8s} | {'llm(s)':6s} | {'tool(s)':7s} | {'err':3s}")
    print("-" * 96)
    for r in rows:
        print(
            f"{r['instance_id']:24s} | {('PASS' if r['passed'] else 'FAIL'):4s} | {r['steps']:4d} | "
            f"{r['total_tokens']:8d} | {r['cache_hit_rate']*100:5.1f}% | {r['cost_usd']:8.5f} | "
            f"{r['llm_s']:6.1f} | {r['tool_s']:7.2f} | {r['tool_errors']:3d}"
        )
    print("-" * 96)

    print("\n[1] Skyline 核心指标（CS2680 A3 排行榜三维度）")
    print(f"  - Tasks Solved        : {solved} / {n} ({(solved/n*100):.1f}%)")
    print(f"  - Total Cost          : ${tot_cost:.5f}  | Cost / Solved Task : ${tot_cost/solved:.5f}" if solved else f"  - Total Cost: ${tot_cost:.5f}")
    print(f"  - Total Time          : {tot_time:.1f}s   | Time / Solved Task : {tot_time/solved:.2f}s" if solved else f"  - Total Time: {tot_time:.1f}s")
    print(f"  - Overall Cache Hit   : {(tot_cached/tot_prompt*100) if tot_prompt else 0:.1f}% ({tot_cached:,} / {tot_prompt:,} prompt tokens)")
    print(f"  - Latency Breakdown   : LLM={tot_llm_s:.1f}s ({tot_llm_s/max(tot_time,0.01)*100:.1f}%) | Tool={tot_tool_s:.1f}s ({tot_tool_s/max(tot_time,0.01)*100:.1f}%)")

    print("\n[2] 上下文膨胀元凶（按工具输出的“复利字符数 = 输出长度 × 剩余轮数”排序）")
    tot_comp = sum(agg_tool_compounded.values()) or 1
    for tname, comp_chars in sorted(agg_tool_compounded.items(), key=lambda x: x[1], reverse=True):
        print(f"  - {tname:14s}: 原始输出 {agg_tool_chars[tname]:7,} chars | 复利上下文 {comp_chars:9,} chars ({comp_chars/tot_comp*100:5.1f}%)")

    print("\n[3] 浪费与异常诊断（直接对应 Step 2 ~ Step 4 优化机会）")
    print(f"  - 不可解题黑洞        : 占总 Token {unsolvable_tokens/max(tot_tokens,1)*100:.1f}% ({unsolvable_tokens:,}) | 占总耗时 {unsolvable_time/max(tot_time,0.01)*100:.1f}% ({unsolvable_time:.1f}s)")
    print(f"  - Prompt Cache 击穿   : 共检测到 {len(all_cache_drops)} 次")
    for iid, cd in all_cache_drops[:5]:
        print(f"      * {iid} Step {cd['step']}: cached_tokens {cd['prev_cached']} -> {cd['curr_cached']} (-{cd['drop']})")
    print(f"  - 无范围整读大文件    : 共检测到 {len(all_blind_reads)} 次（read_file > 3000 chars 且未传 start_line）")
    for iid, br in all_blind_reads[:5]:
        print(f"      * {iid} Step {br['step']}: {br['path']} ({br['chars']:,} chars × 后续 {br['remaining_turns']} 轮)")

    # 若指定了 --exp，将完整体检 JSON 落盘供后续消融对比与画 Pareto 图
    if args.exp:
        out_path = EVAL_DIR / "results" / args.exp / f"{args.exp}_profile.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        summary = {
            "exp": args.exp,
            "total_tasks": n,
            "solved_tasks": solved,
            "pass_rate": round(solved / n, 4) if n else 0.0,
            "total_tokens": tot_tokens,
            "total_prompt_tokens": tot_prompt,
            "total_cached_tokens": tot_cached,
            "cache_hit_rate": round(tot_cached / tot_prompt, 4) if tot_prompt else 0.0,
            "total_cost_usd": round(tot_cost, 6),
            "cost_per_solved_usd": round(tot_cost / solved, 6) if solved else None,
            "total_time_s": round(tot_time, 2),
            "time_per_solved_s": round(tot_time / solved, 2) if solved else None,
            "llm_time_s": round(tot_llm_s, 2),
            "tool_time_s": round(tot_tool_s, 2),
            "cache_drop_count": len(all_cache_drops),
            "blind_full_read_count": len(all_blind_reads),
            "tasks": rows,
        }
        out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\n体检报告已落盘: {out_path}")


if __name__ == "__main__":
    main()
```

### 4.1 零成本热身：先用 `profiler.py` 体检你的 A2 历史日志！

在花一分钱跑新实验前，先直接跑一遍 A2 的日志，验证脚本无 Bug，并亲眼看看 A2 隐藏的浪费：

```bash
uv run python eval/profiler.py \
  --log-dir ../assignment2/madsLoop_logs_v1 \
  --result-json ../assignment2/eval/baseline_v1.json
```

你应该会立刻看到几个非常扎眼的发现（例如 `hard_largefile_01` Step 2 无范围整读了 7,084 字符的 `billing.py` 并在后续 4 轮反复计费；`unsolvable_ext_01` 占了总 Token 的 42% 和总耗时的近 70%）。

---

## 5. 跑通 A3 `v0_baseline` 全量 12 题并制定《优化假设清单》

### 5.1 先跑 2 道新题冒烟测试

```bash
uv run python eval/dispatcher.py \
  --exp v0_smoke \
  --workers 2 \
  --only a3_multifile_order_01 a3_hugefile_log_01
```

确认克隆、Agent 运行、日志归档、严格 `git apply` 验分全部正常后，再跑全量 12 题。

### 5.2 跑全量 12 题并锁定 `v0_baseline`

```bash
uv run python eval/dispatcher.py --exp v0_baseline --workers 4 --task-timeout 180
uv run python eval/profiler.py --exp v0_baseline
```

运行结束后，你会得到两份永久冻结的基准资产：
- `logs/v0_baseline/*.jsonl`（12 道题的完整基线轨迹，随时可导入 A1 `Mads-Lens` 回放）
- `eval/results/v0_baseline/v0_baseline_profile.json`（所有后续消融实验的对照基准）

### 5.3 根据体检报告填写你的《A3 优化假设清单》

在进入 Step 2 之前，建议在 `assignment3/NOTES_BASELINE.md` 里记下你在 `v0_baseline` 中看到的 **Top 4 瓶颈**，并把每个瓶颈映射到后续步骤的假设（这会直接成为你最终 `blog.md` 的第一章素材！）：

```markdown
# v0_baseline 体检与优化假设清单

- 基线成绩：Solved = ?/12 | Cost/Solved = $? | Time/Solved = ?s | Cache Hit = ?%
- Top 1 瓶颈（Prompt Cache 击穿 / 历史改写）：检测到 X 次缓存击穿，主要发生在 ... -> 对应 Step 2
- Top 2 瓶颈（上下文复利膨胀）：`read_file` / `run_bash` 复利字符占比 ?%，盲读大文件 X 次 -> 对应 Step 3
- Top 3 瓶颈（串行工具与步数过多）：跨文件任务平均 X 步 -> 对应 Step 3 并发工具执行
- Top 4 瓶颈（模型单价与不可解题空转）：不可解题消耗 ?% Token，探索阶段全程用高价模型 -> 对应 Step 4 路由与早停
```

---

## 6. Step 1 验收自检清单（Checklist）

完成以下全部勾选后，即可进入 **A3 Step 2（前缀稳定性与 Prompt Caching 极致优化）**：

- [ ] `assignment3/` 已独立初始化为 `uv` 工程，且 A2 的 `src/` 基线已迁入并能通过 `uv run python -m src.cli --help`
- [ ] `eval/setup_a3_repos.py` 已成功生成 12 道分层压测题，且验证了全部 12 题初始 `pytest` 均为 FAIL
- [ ] `eval/dispatcher.py` 支持并发调度（`--workers`）、实验目录隔离（`--exp`）、单题超时熔断与严格 `git apply` 防作弊验分
- [ ] `eval/profiler.py` 已在 A2 历史日志与 A3 `v0_baseline` 上跑通，输出 Skyline 指标、工具复利字符占比、Cache 击穿次数与大文件盲读统计
- [ ] 已永久落盘 `eval/results/v0_baseline/v0_baseline_profile.json` 与 `logs/v0_baseline/*.jsonl`
- [ ] 已基于真实 Profiling 数据写下 `v0_baseline` 的 Top 瓶颈与优化假设清单
