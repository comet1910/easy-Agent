# A2 Step 1 详细实操指南：从零搭建最小可运行的 Agent Loop（`madsLoop`）

> 目标：不依赖任何 Agent 框架，仅用纯 Python + `openai` SDK，从零写出一个约 250 行的最小 Coding Agent 运行时（`madsLoop`），让它能在目标代码仓库里**自主找文件、读代码、改代码、跑测试并修通一个真实 Bug**。

```text
                       ┌───────────────────────────────────────────────┐
                       │                 madsLoop (while)              │
                       │                                               │
  Task Prompt ────────►│  1. 组装 messages + TOOL_SCHEMAS              │
                       │  2. 调用 OpenAI 兼容 API                       │
                       │  3. 检查 response.choices[0].message          │
                       │       ├── 无 tool_calls ──► 输出最终答复并退出  │
                       │       └── 有 tool_calls                       │
                       │             │                                 │
                       │             ▼                                 │
                       │  4. 本地执行工具 (list/read/grep/edit/bash)    │
                       │  5. 将 role="tool" 结果追加回 messages         │
                       └─────────────────────┬─────────────────────────┘
                                             │
                                       进入下一轮循环
```

下面按 **7 个小步**手把手推进，每一步都有明确的验证方式。

---

## 1. 初始化项目与目录结构（使用 `uv`）

在 `assignment2/` 目录下初始化 Python 环境并安装最小依赖：

```bash
cd assignment2
uv init --no-readme
uv add openai python-dotenv
uv add --dev pytest
```

按以下结构规划文件（与课程规范及后续 Step 2–4 保持一致）：

```text
assignment2/
├── pyproject.toml
├── .env                    # API Key / Base URL / Model 配置（不要提交到 Git）
├── src/
│   ├── __init__.py         # 空文件，方便用 python -m src.cli 运行
│   ├── prompts.py          # System Prompt 定义
│   ├── tools.py            # 5 个核心工具的 JSON Schema 与执行函数
│   ├── agentic_loop.py     # 核心 while 循环与消息管理
│   └── cli.py              # 命令行入口
└── toy_repo/               # 第 7 步创建的玩具测试仓库（用于验收）
```

先创建目录和空文件：

```bash
mkdir -p src
touch src/__init__.py src/prompts.py src/tools.py src/agentic_loop.py src/cli.py
```

---

## 2. 配置环境变量并验证 API 的 Tool Calling 能力

**不要还没测通 API 就开始写整个 Agent！**

1. 在 `assignment2/.env` 中填入你的模型配置（支持任何 OpenAI 兼容接口）：

```dotenv
# 示例 1：CS2680 课程代理（如有课程 Key）
# LLM_BASE_URL=https://api.cs2680.com/v1
# LLM_API_KEY=你的课程Key
# LLM_MODEL=qwen3.6-35b-a3b

# 示例 2：DeepSeek / Qwen / OpenAI / OpenRouter / 本地 vLLM 等兼容接口
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=sk-xxxxxxxx
LLM_MODEL=deepseek-chat
```

2. 在终端执行一条快速测试命令，**重点确认模型能正常返回 `tool_calls`**：

```bash
uv run python -c '
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(base_url=os.getenv("LLM_BASE_URL"), api_key=os.getenv("LLM_API_KEY"))
resp = client.chat.completions.create(
    model=os.getenv("LLM_MODEL"),
    messages=[{"role": "user", "content": "请调用 get_time 工具查询当前时间"}],
    tools=[{
        "type": "function",
        "function": {
            "name": "get_time",
            "description": "获取当前时间",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    }],
)
msg = resp.choices[0].message
print("content:", msg.content)
print("tool_calls:", msg.tool_calls)
'
```

**验收标准**：终端打印的 `tool_calls` 不为 `None`，且能看到 `name='get_time'`。如果模型把 JSON 写在了 `content` 里而 `tool_calls` 是 `None`，说明该模型/端点不支持标准 Function Calling，需先更换支持 Tool Use 的模型或端点。

---

## 3. 编写最小 System Prompt（`src/prompts.py`）

Step 1 的 Prompt 保持简短、清晰、可执行即可（后续 Step 4 再根据真实失败日志迭代）：

```python
SYSTEM_PROMPT = """你是一个严谨的软件工程 Coding Agent，负责在给定的代码仓库中排查并修复问题。

你只能通过提供的工具来查看文件、搜索代码、编辑文件和运行命令。请遵循以下工作流：
1. 先探索仓库结构，找到相关代码和测试文件。
2. 优先运行现有测试复现问题，仔细阅读报错堆栈，不要凭空猜测。
3. 使用 edit_file 做最小且精准的修改；修改前先用 read_file 确认上下文。
4. 修改完成后，必须重新运行测试确认问题已修复且未破坏其他测试。
5. 当所有验证都通过后，停止调用工具，直接用简洁中文总结根因、改动文件和验证结果。
"""
```

---

## 4. 实现 5 个核心工具与分发器（`src/tools.py`）

一个工具系统由两部分组成：
1. **`TOOL_SCHEMAS`**：发给 LLM 看的 JSON Schema，告诉模型“有哪些工具、参数是什么”。
2. **执行函数 + `execute_tool()`**：收到模型的 `tool_calls` 后，在目标仓库 `cwd` 中真正执行并返回字符串结果。

### 关键设计原则（Step 1 就要养成好习惯）
- **所有路径必须基于 `cwd` 解析**：并且做目录越界检查，防止 Agent 误改仓库外部文件。
- **`read_file` 必须带行号与范围限制**：返回 `行号 | 内容`，默认一次最多读 200 行，避免大文件直接撑爆上下文。
- **`edit_file` 要求唯一匹配**：如果 `old_str` 找不到或出现多次，返回明确报错，不静默修改。
- **`run_bash` 必须带超时**：Step 1 先给 30 秒超时与简单输出截断，避免卡死。

在 `src/tools.py` 中写入以下实现：

```python
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

# 1. 发给模型的工具 Schema 列表
TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "列出仓库中指定目录下的文件和子目录（自动忽略 .git、__pycache__ 等无关目录）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "相对仓库根目录的路径，默认为 '.'",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "按行号范围读取文件内容，输出带行号。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "相对仓库根目录的文件路径"},
                    "start_line": {"type": "integer", "description": "起始行号（从 1 开始，默认 1）"},
                    "end_line": {"type": "integer", "description": "结束行号（包含，默认 200）"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grep_search",
            "description": "在仓库中按关键词搜索文本，返回匹配的 文件路径:行号:内容。",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "要搜索的关键词或正则"},
                    "path": {"type": "string", "description": "限定搜索的子目录或文件，默认为 '.'"},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "精准替换文件中的某段文本。old_str 必须在文件中唯一出现。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "相对仓库根目录的文件路径"},
                    "old_str": {"type": "string", "description": "要被替换的原始文本（需完全匹配缩进与换行）"},
                    "new_str": {"type": "string", "description": "替换后的新文本"},
                },
                "required": ["path", "old_str", "new_str"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_bash",
            "description": "在仓库根目录执行 Shell 命令（如运行 pytest、git diff 等）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "要执行的 Shell 命令"},
                },
                "required": ["command"],
            },
        },
    },
]

IGNORE_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache"}


def _safe_path(cwd: Path, rel_path: str) -> Path:
    """将相对路径安全地解析到 cwd 内部，防止目录穿越。"""
    target = (cwd / rel_path).resolve()
    root = cwd.resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"路径越界，禁止访问仓库外部: {rel_path}")
    return target


def list_files(cwd: Path, path: str = ".") -> str:
    target = _safe_path(cwd, path)
    if not target.exists():
        return f"Error: 路径不存在: {path}"
    if target.is_file():
        return str(target.relative_to(cwd.resolve()))

    results: list[str] = []
    for root, dirs, files in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in IGNORE_DIRS)
        for f in sorted(files):
            rel = (Path(root) / f).relative_to(cwd.resolve())
            results.append(str(rel))
            if len(results) >= 200:
                results.append("... (结果超过 200 条已截断)")
                return "\n".join(results)
    return "\n".join(results) if results else "(空目录)"


def read_file(cwd: Path, path: str, start_line: int = 1, end_line: int = 200) -> str:
    target = _safe_path(cwd, path)
    if not target.is_file():
        return f"Error: 文件不存在: {path}"
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    total = len(lines)
    start = max(1, start_line)
    end = min(total, max(start, end_line))
    numbered = [f"{i:4d} | {lines[i - 1]}" for i in range(start, end + 1)]
    header = f"File: {path} (lines {start}-{end} of {total})"
    return header + "\n" + "\n".join(numbered)


def grep_search(cwd: Path, pattern: str, path: str = ".") -> str:
    target = _safe_path(cwd, path)
    if not target.exists():
        return f"Error: 路径不存在: {path}"
    proc = subprocess.run(
        ["grep", "-rn", "--exclude-dir=.git", "--exclude-dir=__pycache__", pattern, str(target)],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode not in (0, 1):
        return f"Error: grep 执行失败: {proc.stderr.strip()}"
    lines = proc.stdout.splitlines()
    if not lines:
        return "(无匹配结果)"
    root_prefix = str(cwd.resolve()) + os.sep
    cleaned = [line.replace(root_prefix, "", 1) for line in lines[:50]]
    if len(lines) > 50:
        cleaned.append(f"... (共 {len(lines)} 条，仅展示前 50 条)")
    return "\n".join(cleaned)


def edit_file(cwd: Path, path: str, old_str: str, new_str: str) -> str:
    target = _safe_path(cwd, path)
    if not target.is_file():
        return f"Error: 文件不存在: {path}"
    content = target.read_text(encoding="utf-8")
    count = content.count(old_str)
    if count == 0:
        return f"Error: 未在 {path} 中找到 old_str，请先用 read_file 核对原文和缩进。"
    if count > 1:
        return f"Error: old_str 在 {path} 中匹配到 {count} 处，请提供更多上下文使其唯一。"
    updated = content.replace(old_str, new_str, 1)
    target.write_text(updated, encoding="utf-8")
    return f"OK: 已成功更新 {path}。"


def run_bash(cwd: Path, command: str) -> str:
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        return "Error: 命令执行超时（>30s）。"

    output = f"exit_code: {proc.returncode}\n"
    if proc.stdout:
        output += f"--- stdout ---\n{proc.stdout}\n"
    if proc.stderr:
        output += f"--- stderr ---\n{proc.stderr}\n"
    # 简单截断，防止单次测试日志撑爆上下文（Step 2 会升级为头尾保留）
    if len(output) > 8000:
        output = output[:8000] + "\n... (输出过长已截断)"
    return output.strip()


# 2. 工具统一分发入口
def execute_tool(name: str, args: dict[str, Any], cwd: Path) -> str:
    try:
        if name == "list_files":
            return list_files(cwd, path=args.get("path", "."))
        if name == "read_file":
            return read_file(
                cwd,
                path=args["path"],
                start_line=int(args.get("start_line", 1)),
                end_line=int(args.get("end_line", 200)),
            )
        if name == "grep_search":
            return grep_search(cwd, pattern=args["pattern"], path=args.get("path", "."))
        if name == "edit_file":
            return edit_file(cwd, path=args["path"], old_str=args["old_str"], new_str=args["new_str"])
        if name == "run_bash":
            return run_bash(cwd, command=args["command"])
        return f"Error: 未知工具名 '{name}'"
    except Exception as e:
        # 绝不让工具异常直接打崩整个 Agent Loop，把错误返给模型自纠
        return f"Error: 工具 {name} 执行异常: {type(e).__name__}: {e}"
```

---

## 5. 实现核心 Agentic Loop（`src/agentic_loop.py`）

这是整个 `madsLoop` 的心脏。注意两个非常容易踩坑的细节：
1. **构造 `assistant` 消息要干净**：不要直接把 `openai` SDK 的对象原封不动塞进 `messages`（部分兼容 API 会拒绝多余的 `None` 字段），手动构造成标准字典最稳妥。
2. **每个 `tool_call` 必须一一对应一条 `role: "tool"` 消息**，且 `tool_call_id` 必须严格一致，否则下一轮请求会报 400。

在 `src/agentic_loop.py` 中写入：

```python
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openai import OpenAI

from src.prompts import SYSTEM_PROMPT
from src.tools import TOOL_SCHEMAS, execute_tool


def run_agent_loop(
    client: OpenAI,
    model: str,
    prompt: str,
    cwd: Path,
    max_steps: int = 20,
) -> dict[str, Any]:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    total_prompt_tokens = 0
    total_completion_tokens = 0

    for step in range(1, max_steps + 1):
        print(f"\n========== Step {step}/{max_steps} ==========")

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=TOOL_SCHEMAS,
        )

        # 统计 Token 用量
        if response.usage:
            total_prompt_tokens += response.usage.prompt_tokens or 0
            total_completion_tokens += response.usage.completion_tokens or 0
            print(
                f"[Usage] prompt={response.usage.prompt_tokens}, "
                f"completion={response.usage.completion_tokens}"
            )

        msg = response.choices[0].message

        # 构造干净的 assistant 消息写回历史
        assistant_msg: dict[str, Any] = {
            "role": "assistant",
            "content": msg.content or "",
        }
        if msg.tool_calls:
            assistant_msg["tool_calls"] = [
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
        messages.append(assistant_msg)

        if msg.content:
            print(f"[Assistant]\n{msg.content}")

        # 终止条件 1：模型不再调用工具，任务结束
        if not msg.tool_calls:
            print("\n[Done] Agent 已主动结束任务。")
            return {
                "status": "completed",
                "steps": step,
                "final_response": msg.content or "",
                "total_prompt_tokens": total_prompt_tokens,
                "total_completion_tokens": total_completion_tokens,
            }

        # 逐个执行工具并回填 Observation
        for tc in msg.tool_calls:
            tool_name = tc.function.name
            raw_args = tc.function.arguments or "{}"
            print(f"[Tool Call] {tool_name}({raw_args[:200]})")

            try:
                args = json.loads(raw_args)
                if not isinstance(args, dict):
                    raise ValueError("工具参数必须是 JSON 对象")
            except Exception as e:
                result = f"Error: 参数 JSON 解析失败: {e}。原始参数: {raw_args}"
            else:
                result = execute_tool(tool_name, args, cwd=cwd)

            preview = result[:300].replace("\n", " ")
            print(f"[Tool Result] ({len(result)} chars) {preview}")

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                }
            )

    # 终止条件 2：达到最大步数
    print(f"\n[Stopped] 达到最大步数上限 ({max_steps})。")
    return {
        "status": "max_steps_reached",
        "steps": max_steps,
        "final_response": "",
        "total_prompt_tokens": total_prompt_tokens,
        "total_completion_tokens": total_completion_tokens,
    }
```

---

## 6. 编写命令行入口（`src/cli.py`）

把 `dotenv` 加载、`argparse` 参数解析和 `run_agent_loop` 串起来：

```python
from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from src.agentic_loop import run_agent_loop


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Mads-Loop: Minimal Coding Agent Harness")
    parser.add_argument("-p", "--prompt", required=True, help="给 Agent 的任务描述")
    parser.add_argument("--cwd", default=".", help="目标代码仓库目录（默认当前目录）")
    parser.add_argument("--model", default=os.getenv("LLM_MODEL"), help="模型名（默认读取 .env）")
    parser.add_argument("--max-steps", type=int, default=20, help="最大循环步数（默认 20）")
    args = parser.parse_args()

    api_key = os.getenv("LLM_API_KEY")
    base_url = os.getenv("LLM_BASE_URL")
    if not api_key or not args.model:
        raise SystemExit("Error: 请在 .env 中配置 LLM_API_KEY 和 LLM_MODEL。")

    cwd = Path(args.cwd).resolve()
    if not cwd.is_dir():
        raise SystemExit(f"Error: 目录不存在: {cwd}")

    client = OpenAI(base_url=base_url, api_key=api_key)
    summary = run_agent_loop(
        client=client,
        model=args.model,
        prompt=args.prompt,
        cwd=cwd,
        max_steps=args.max_steps,
    )
    print("\n========== Summary ==========")
    print(summary)


if __name__ == "__main__":
    main()
```

---

## 7. 构造“玩具 Bug 仓库”端到端验收

现在用 1 分钟造一个小仓库，故意埋 2 个小 Bug，测试你的 `madsLoop` 能否全自动修通。

### 7.1 创建 `toy_repo/`

```bash
cd assignment2
mkdir -p toy_repo
```

新建 `toy_repo/stats.py`（里面故意埋了两个 Bug：空列表未抛异常 + 偶数长度中位数计算错误）：

```python
def mean(nums: list[float]) -> float:
    return sum(nums) / len(nums)


def median(nums: list[float]) -> float:
    if not nums:
        raise ValueError("nums cannot be empty")
    s = sorted(nums)
    mid = len(s) // 2
    # Bug: 偶数长度时只取了右中位数，没有取中间两数的平均值
    return float(s[mid])
```

新建 `toy_repo/test_stats.py`：

```python
import pytest
from stats import mean, median


def test_mean_normal():
    assert mean([2, 4, 6]) == 4.0


def test_mean_empty():
    with pytest.raises(ValueError):
        mean([])


def test_median_odd():
    assert median([3, 1, 2]) == 2.0


def test_median_even():
    assert median([1, 2, 3, 4]) == 2.5
```

### 7.2 先确认测试确实是失败的（红灯）

```bash
uv run pytest toy_repo
```

你应该看到 `2 failed, 2 passed`（`test_mean_empty` 和 `test_median_even` 失败）。

### 7.3 启动你的 `madsLoop` 自动修复！

```bash
uv run python -m src.cli \
  --cwd ./toy_repo \
  -p "请运行 pytest 检查当前仓库的测试失败情况，定位并修复 stats.py 中的所有 Bug，最后确保所有测试全部通过。"
```

### 7.4 观察理想运行轨迹

如果一切正常，你会在终端看到类似下面 4～6 步的完整闭环：
1. **Step 1**：调用 `list_files` 或直接 `run_bash("uv run pytest")` / `run_bash("pytest")`。
2. **Step 2**：看到 `test_mean_empty` 和 `test_median_even` 报错，调用 `read_file("stats.py")` 和 `read_file("test_stats.py")`。
3. **Step 3**：调用 `edit_file("stats.py", ...)` 修复两个函数。
4. **Step 4**：再次调用 `run_bash("pytest")` 看到 `4 passed`。
5. **Step 5**：不再调用工具，输出修复总结并正常退出。

最后再手工复核一次：

```bash
uv run pytest toy_repo
```

看到 `4 passed`，恭喜你——你的第一个纯手写 Coding Agent Loop 正式跑通了！

---

## 8. 常见坑点排查

- **`pytest` 命令找不到（`command not found: pytest`）**：`run_bash` 默认用系统 Shell，可能不在 `uv` 虚拟环境中。可以在 `toy_repo` 的提示词里说明用 `uv run pytest`，或者在 `run_bash` 中继承当前虚拟环境的 `PATH`（实际上当你通过 `uv run python -m src.cli` 启动时，`PATH` 通常已经自动包含 `.venv/bin`）。
- **API 报错 `400 Bad Request`（tool_call_id 不匹配）**：检查 `agentic_loop.py` 中，如果模型一次返回了多个 `tool_calls`（并行工具调用），循环是否给**每一个** `tc` 都追加了一条 `{"role": "tool", "tool_call_id": tc.id, ...}`。少一条就会报错。
- **Agent 改了 `assignment2/` 下的文件而不是 `toy_repo/`**：检查是否漏传了 `--cwd ./toy_repo`，以及 `execute_tool` 中每个工具是否都使用了传入的 `cwd` 而不是默认的当前进程工作目录。
- **`edit_file` 反复提示找不到 `old_str`**：通常是模型凭记忆写 `old_str` 导致空格/缩进差了一位。确认 `read_file` 输出了准确原文，并且错误提示明确引导模型重新 `read_file`。
- **模型陷入死循环不退出**：先用 `--max-steps 10` 限制步数观察终端打印；这类问题正是 Step 2 要重点加入“重复调用检测 + 轨迹日志”来解决的。

---

## 9. Step 1 完成自检清单

- [ ] `uv` 环境与 `src/` 目录结构已搭建完成，API Tool Calling 连通性测试通过
- [ ] 实现并验证了 5 个核心工具：`list_files`、`read_file`、`grep_search`、`edit_file`、`run_bash`
- [ ] `run_agent_loop` 能完整驱动多轮“模型思考 → 工具执行 → Observation 回填 → 自动终止”
- [ ] 在 `toy_repo/` 上成功运行 `src.cli`，Agent 自主定位并修复了全部 Bug，且 `pytest` 全绿
- [ ] 终端能清晰看到每一步的工具调用、返回摘要和累计 Token 消耗

> **下一步（Step 2 预告）**：在现有骨架上升级工程鲁棒性——加入头尾保留的智能输出截断、重复死循环检测、API 指数退避重试，以及符合标准 Schema 的 `--log` `.jsonl` 轨迹落盘（并可对接 A1 的 `Mads-Lens` 可视化复盘）。
