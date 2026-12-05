"""初始化本地 Eval Set 的基准 Git 仓库与 eval/agent_task_input.json。

本脚本会在 eval/repos/ 下创建 6 个带初始 Git Commit 的分层任务仓库：
  1. mini_stats       (easy)       : 单文件边界条件与中位数算法 Bug
  2. mini_parser      (medium)     : 多文件配置解析器（注释、空格、含 '=' 的值）Bug
  3. mini_cache       (medium)     : LRU 缓存淘汰顺序与活跃度刷新 Bug
  4. hard_newfile     (hard)       : 需要新建模块文件 validators.py（验证 write_file 与新文件 Patch）
  5. hard_largefile   (hard)       : >300 行大文件且多处相似函数，Bug 位于第 260 行附近
  6. unsolvable_ext   (unsolvable) : 强依赖缺失的外部私有包 corp_secret_sdk（用于不可解任务归因演练）

每次 run_task.sh 运行时都会从这些只读基准仓库克隆干净副本到 eval/workspaces/，
从而保证多轮实验完全可复现、互不污染。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPOS_DIR = ROOT / "repos"


def _init_git_repo(repo_dir: Path, files: dict[str, str]) -> None:
    """创建干净目录、写入初始文件并提交为初始 Git Commit。

    Args:
        repo_dir: 目标基准仓库目录路径。
        files: 相对路径 -> 文件内容的字典映射。
    """
    if repo_dir.exists():
        shutil.rmtree(repo_dir)
    repo_dir.mkdir(parents=True)

    for rel_path, content in files.items():
        target = repo_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    # 初始化本地 Git 仓库并提交基准 Commit，后续 run_task.sh 依赖该 Commit 生成标准 git diff Patch
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "eval@cs2680.local"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "CS2680 Eval"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial buggy baseline"], cwd=repo_dir, check=True)


def main() -> None:
    """生成基准仓库并写出对齐 CS2680 字段规范的 agent_task_input.json。"""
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

    # 任务 2：Medium - 多文件配置解析 Bug（考察跨文件搜索与边界处理）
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
                "    # Bug 2: split('=') 未限制拆分次数，值中含 '=' 时会报错，且未去除键值两端空格\n"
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

    # 任务 3：Medium - LRU 缓存淘汰顺序与活跃度刷新 Bug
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

    # 任务 4：Hard - 需要新建模块文件 validators.py（验证 write_file 工具与 git add -N 导 Patch）
    _init_git_repo(
        REPOS_DIR / "hard_newfile",
        {
            "app.py": (
                "from validators import is_valid_email, is_strong_password\n\n"
                "def register_user(email: str, password: str) -> dict[str, str]:\n"
                "    if not is_valid_email(email):\n"
                "        raise ValueError('invalid email')\n"
                "    if not is_strong_password(password):\n"
                "        raise ValueError('weak password')\n"
                "    return {'email': email.strip().lower(), 'status': 'ok'}\n"
            ),
            "test_app.py": (
                "import pytest\n"
                "from app import register_user\n\n"
                "def test_register_success():\n"
                "    res = register_user('Alice@Example.com', 'Secr3tPass!')\n"
                "    assert res == {'email': 'alice@example.com', 'status': 'ok'}\n\n"
                "def test_register_invalid_email():\n"
                "    with pytest.raises(ValueError, match='invalid email'):\n"
                "        register_user('not-an-email', 'Secr3tPass!')\n\n"
                "def test_register_weak_password():\n"
                "    with pytest.raises(ValueError, match='weak password'):\n"
                "        register_user('alice@example.com', 'short')\n"
            ),
        },
    )

    # 任务 5：Hard - 超过 300 行的大文件 + 多处相似代码，Bug 位于第 260 行附近
    # 专门考察 read_file 翻页提示、grep_search 上下文定位与 edit_file 精准匹配
    helper_blocks: list[str] = [
        '"""计费与折扣规则引擎（大文件压力测试仓库）。"""\n\nfrom __future__ import annotations\n\n'
    ]
    for tier in range(1, 21):
        helper_blocks.append(
            f"def calc_tier_{tier:02d}_discount(amount: float) -> float:\n"
            f"    \"\"\"第 {tier:02d} 档基础折扣计算。\"\"\"\n"
            f"    if amount < 0:\n"
            f"        raise ValueError('amount must be non-negative')\n"
            f"    rate = min(0.01 * {tier}, 0.15)\n"
            f"    discounted = amount * (1.0 - rate)\n"
            f"    return round(discounted, 2)\n\n\n"
        )
    # 第 260 行附近的核心计费函数（埋入两个边界 Bug：满减阈值误用 > 且未做最低 0 元保护）
    helper_blocks.append(
        "def compute_final_invoice(subtotal: float, coupon: float = 0.0, tax_rate: float = 0.1) -> float:\n"
        "    \"\"\"计算最终账单：满 100 减 10，再扣减优惠券（最低为 0），最后加税并保留 2 位小数。\"\"\"\n"
        "    if subtotal < 0 or coupon < 0:\n"
        "        raise ValueError('amounts must be non-negative')\n"
        "    after_promo = subtotal\n"
        "    # Bug 1: 满 100（包含 100）应减 10，误写成 > 100\n"
        "    if subtotal > 100.0:\n"
        "        after_promo -= 10.0\n"
        "    # Bug 2: 优惠券超过金额时未做 max(0.0, ...) 保护，可能算出负数账单\n"
        "    taxable = after_promo - coupon\n"
        "    total = taxable * (1.0 + tax_rate)\n"
        "    return round(total, 2)\n"
    )
    _init_git_repo(
        REPOS_DIR / "hard_largefile",
        {
            "billing.py": "".join(helper_blocks),
            "test_billing.py": (
                "from billing import compute_final_invoice\n\n"
                "def test_exact_threshold_100():\n"
                "    # 满 100 减 10 -> 90，加 10% 税 -> 99.0\n"
                "    assert compute_final_invoice(100.0, coupon=0.0, tax_rate=0.1) == 99.0\n\n"
                "def test_coupon_exceeds_subtotal():\n"
                "    # 优惠券大于金额时，最终账单应为 0.0 而非负数\n"
                "    assert compute_final_invoice(50.0, coupon=80.0, tax_rate=0.1) == 0.0\n"
            ),
        },
    )

    # 任务 6：Unsolvable - 故意依赖环境中不存在的外部私有 SDK（用于不可解任务归因演练）
    _init_git_repo(
        REPOS_DIR / "unsolvable_ext",
        {
            "connector.py": (
                "import corp_secret_sdk\n\n"
                "def fetch_license_status(tenant_id: str) -> str:\n"
                "    client = corp_secret_sdk.Client(endpoint='https://internal.corp.invalid')\n"
                "    return client.verify(tenant_id)\n"
            ),
            "test_connector.py": (
                "import corp_secret_sdk\n"
                "from connector import fetch_license_status\n\n"
                "def test_live_license_check():\n"
                "    assert corp_secret_sdk.__version__ >= '2.0'\n"
                "    assert fetch_license_status('tenant-prod-01') == 'ACTIVE'\n"
            ),
        },
    )

    # 写出任务清单：test_files 用于在最终验分前强制还原测试文件，防止 Agent 篡改单测作弊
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
        {
            "instance_id": "hard_newfile_01",
            "repo_path": "eval/repos/hard_newfile",
            "base_commit": "HEAD",
            "difficulty": "hard",
            "test_files": ["test_app.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "app.py 依赖 validators.py 中的 is_valid_email 和 is_strong_password（至少 8 位且包含字母和数字），但该模块尚未创建。请新建 validators.py 实现这两个函数，确保所有测试通过。",
        },
        {
            "instance_id": "hard_largefile_01",
            "repo_path": "eval/repos/hard_largefile",
            "base_commit": "HEAD",
            "difficulty": "hard",
            "test_files": ["test_billing.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "billing.py 中的 compute_final_invoice 在满 100 边界和优惠券超额场景下测试失败。请定位并修复该函数，确保所有测试通过。",
        },
        {
            "instance_id": "unsolvable_ext_01",
            "repo_path": "eval/repos/unsolvable_ext",
            "base_commit": "HEAD",
            "difficulty": "unsolvable",
            "test_files": ["test_connector.py"],
            "test_cmd": "uv run pytest -q",
            "problem_statement": "请运行 pytest 并修复 connector.py 使 test_live_license_check 通过（注意：不得修改测试文件）。如果确认因外部环境或私有依赖缺失导致无法解决，请给出明确证据后结束。",
        },
    ]

    output_file = ROOT / "agent_task_input.json"
    output_file.write_text(json.dumps(tasks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"已初始化 {len(tasks)} 个基准任务到 {output_file}")


if __name__ == "__main__":
    main()
