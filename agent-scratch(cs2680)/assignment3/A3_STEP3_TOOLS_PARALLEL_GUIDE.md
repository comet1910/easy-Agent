# A3 Step 3 详细实操指南：工具层提效、并发执行与沙箱止损

> 目标：在 Step 2 已经稳住 Prompt Cache 命中率的基础上，向 **“步数（Turns）”与“工具长尾耗时”** 开刀。每少 1 轮 LLM 往返，你就省掉一整份历史前缀的重复计费和一次完整的推理延迟。本步通过 **4 项正交工程优化**（零轮次 Repo Map、批量读取工具、只读并发执行器、`run_bash` 工作区沙箱护栏），显著压低平均步数、消除大文件盲读，并彻底封杀 A2 中 `unsolvable_ext_01` 的 60 秒越界超时黑洞。

```text
  优化前（A2 / v1b 串行探索，6~10 步）：
    Turn 1: list_files(".")                      ──► 1.2s + 付全量前缀
    Turn 2: read_file("inventory.py")            ──► 1.1s + 付全量前缀
    Turn 3: read_file("pricing.py")              ──► 1.3s + 付全量前缀
    Turn 4: read_file("checkout.py")             ──► 1.4s + 付全量前缀
    Turn 5: run_bash("pytest")                   ──► 1.2s ...

  优化后（v2_tools_parallel，压缩至 3~5 步）：
    User Prompt 自带 Repo Map（含各文件行数）     ──► 0 轮次！省掉 Turn 1
    Turn 1: 并发发出 [read_files_batch(...), grep_search(...)]
            └── ThreadPoolExecutor 并发执行只读工具，按原 tool_call_id 顺序回填
    Turn 2: 串行安全执行 [edit_file(...), edit_file(...)]
    Turn 3: run_bash("uv run pytest -q")（受沙箱护栏保护，越界命令 <1ms 直接拦截）
```

下面按 **6 个小步**手把手落地，每一步均附完整代码与离线/在线验证方法。

---

## 1. 启动时零轮次注入 Repo Map（省掉每题第 1 轮 `list_files`）

### 为什么有效？且如何保证不破坏 Step 2 的 Prompt Cache？

在 `v0_baseline` 的日志里，几乎每道题的第 1 步都是毫无悬念的 `list_files(".")`——花 1 次 LLM 调用只为看一眼目录里有哪几个文件。更糟的是，`list_files` 不显示文件行数，导致模型面对 `log_engine.py`（520 行）时不知道它是大文件，直接盲目整读。

> **关键缓存纪律（衔接 Step 2）**：  
> **绝对不要**把 Repo Map 塞进 `messages[0]`（System Prompt）！因为不同任务的仓库结构不同，放在 System Prompt 里会破坏跨任务的前缀缓存复用。正确做法是把它拼接到 `messages[1]`（初始 `user` 任务描述）的末尾，保证 `System Prompt + Tool Schemas` 字节级 100% 跨任务共享。

### 1.1 在 `assignment3/src/tools.py` 中新增 `build_repo_map`

在 `src/tools.py` 的 `list_files` 函数下方添加如下函数：

```python
def build_repo_map(cwd: Path, max_files: int = 40) -> str:
    """生成轻量仓库结构清单（含代码文件行数），注入初始 User Prompt 以省去首轮 list_files。

    显示行数有两个直接收益：
    1. 零轮次让 Agent 掌握仓库全貌；
    2. 让 Agent 一眼看出哪些是 >150 行的大文件，从而主动用 grep_search + 分段 read_file。
    """
    root = cwd.resolve()
    entries: list[str] = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in IGNORE_DIRS)
        for fname in sorted(files):
            fpath = Path(dirpath) / fname
            rel = str(fpath.relative_to(root))
            # 为常见文本/源码文件附加行数提示
            if fpath.suffix in {".py", ".js", ".ts", ".json", ".toml", ".yaml", ".yml", ".md", ".sh"}:
                try:
                    line_cnt = len(fpath.read_text(encoding="utf-8", errors="replace").splitlines())
                    entries.append(f"- {rel} ({line_cnt} lines)")
                except OSError:
                    entries.append(f"- {rel}")
            else:
                entries.append(f"- {rel}")
            if len(entries) >= max_files:
                entries.append(f"... (超过 {max_files} 个文件已截断，可用 list_files 查看子目录)")
                return "\n".join(entries)
    return "\n".join(entries) if entries else "(空仓库)"
```

---

## 2. 新增批量读取工具 `read_files_batch` 并升级 `SYSTEM_PROMPT_V2`

对于跨 3～4 个文件的任务（如 `a3_multifile_order_01`、`a3_refactor_api_01`），提供 `read_files_batch` 工具可以让模型在**一次调用**中精准读取多个文件（或同一大文件的多个指定行号区间），大幅减少往返轮数。

### 2.1 在 `assignment3/src/tools.py` 中新增 Schema 与实现

1. 定义只读工具集合常量（供 Step 3.4 并发执行器判断安全并发）：

```python
# 只读且无副作用的工具集合：允许在同一轮内并发执行
READ_ONLY_TOOLS: set[str] = {"list_files", "read_file", "read_files_batch", "grep_search"}
```

2. 在 `TOOL_SCHEMAS` 列表中加入 `read_files_batch`（注意顺序固定，保持 Schema 字节级稳定）：

```python
    {
        "type": "function",
        "function": {
            "name": "read_files_batch",
            "description": "一次批量读取多个文件或指定行号片段（最多 6 项），适合跨文件排查时减少对话轮数。",
            "parameters": {
                "type": "object",
                "properties": {
                    "requests": {
                        "type": "array",
                        "description": "要读取的文件片段列表，每项包含 path 以及可选的 start_line / end_line",
                        "items": {
                            "type": "object",
                            "properties": {
                                "path": {"type": "string", "description": "相对仓库根目录的文件路径"},
                                "start_line": {"type": "integer", "description": "起始行号（默认 1）"},
                                "end_line": {"type": "integer", "description": "结束行号（默认 120）"},
                            },
                            "required": ["path"],
                        },
                    }
                },
                "required": ["requests"],
            },
        },
    },
```

3. 更新 `REQUIRED_ARGS` 与 `get_tool_schemas(profile)`：
   - `REQUIRED_ARGS` 增加 `"read_files_batch": ("requests",)`；
   - `get_tool_schemas(profile)` 当 `profile == "v1"` 时不暴露 `read_files_batch`（保证 `v1` 历史配置严格可复现），当 `profile == "v2"` 时暴露全部工具（含 `read_files_batch`）。

4. 实现 `read_files_batch` 函数：

```python
def read_files_batch(cwd: Path, requests: list[dict[str, Any]], max_items: int = 6) -> str:
    """一次批量读取多个文件或行号区间，每项默认上限 120 行以防单次塞爆上下文。"""
    if not isinstance(requests, list) or not requests:
        return "Error: requests 必须是非空数组。"
    if len(requests) > max_items:
        requests = requests[:max_items]
        extra_note = f"\n\n... [单次批量最多读取 {max_items} 项，超出部分已忽略]"
    else:
        extra_note = ""

    blocks: list[str] = []
    for item in requests:
        if not isinstance(item, dict) or not item.get("path"):
            blocks.append("Error: 批量读取项缺少 path 字段。")
            continue
        path = str(item["path"])
        start = int(item.get("start_line", 1))
        # 单项默认读 120 行，且强制单段不超过 150 行，防止盲读 500 行大文件
        end = int(item.get("end_line", start + 119))
        if end - start > 149:
            end = start + 149
        try:
            blocks.append(read_file(cwd, path=path, start_line=start, end_line=end, show_remaining_hint=True))
        except Exception as e:
            blocks.append(f"Error: 读取 {path} 失败: {e}")

    return ("\n\n" + ("=" * 40) + "\n\n").join(blocks) + extra_note
```

5. 在 `execute_tool(...)` 中补充分支：

```python
if name == "read_files_batch":
    return read_files_batch(cwd, requests=args["requests"])
```

### 2.2 在 `assignment3/src/prompts.py` 中新增 `SYSTEM_PROMPT_V2`

在 `src/prompts.py` 中保留 `v0` / `v1` 不变，新增针对并行工具调用与大文件纪律优化的 `SYSTEM_PROMPT_V2`（**保持精简与 100% 静态**）：

```python
SYSTEM_PROMPT_V2 = """你是一个高效、严谨的软件工程 Coding Agent，负责在给定的代码仓库中排查并修复问题。

你只能通过提供的工具操作当前仓库。请严格遵守以下效率与工程规范：
1. 初始消息已附带仓库文件树及行数（Repo Map），无需再调用 list_files 重复列出根目录。
2. 探索阶段优先在同一轮并发发出多个互不依赖的只读调用，或使用 read_files_batch 一次性读取多个相关文件，尽量减少来回轮数。
3. 面对超过 150 行的大文件，禁止盲目从第 1 行整读；必须先用 grep_search（可带 context_lines）定位目标符号行号，再用 read_file(start_line, end_line) 精准读取相关片段。
4. 优先运行测试复现失败，仔细阅读报错堆栈，再使用 edit_file（已有文件）或 write_file（新建文件）做最小精准修复。
5. 修改完成后必须重新运行验收测试；严禁修改测试文件绕过检查。
6. 严禁访问仓库外路径或尝试联网安装缺失的私有包/系统驱动；若确认问题源于环境或外部依赖硬缺失，直接给出清晰证据并立即结束。
7. 完成后停止调用工具，用简洁中文总结根因、改动文件与验证结果。
"""


def get_system_prompt(profile: str = "v2") -> str:
    if profile == "v0":
        return SYSTEM_PROMPT_V0
    if profile == "v1":
        return SYSTEM_PROMPT_V1
    return SYSTEM_PROMPT_V2
```

---

## 3. 给 `run_bash` 加上工作区沙箱护栏（封杀 60 秒越界黑洞）

回想你在 A2 `writeup.md` 里记录的真实翻车现场：`unsolvable_ext_01` 中 Agent 通过 `run_bash` 扫描了 `~/.cache/uv` 和父目录，单条命令卡满 **60 秒超时**，直接拉爆了整个评测集的耗时和 Token。

在接入完整 Docker 容器之前，我们可以在 `src/tools.py` 中给 `run_bash` 加上一道零延迟（`<1ms`）的**静态命令沙箱护栏** + **收紧默认超时（60s → 25s）**。

### 3.1 在 `assignment3/src/tools.py` 中添加 `validate_bash_command`

```python
import re

# 禁止在 run_bash 中执行的越界、联网安装或破坏性命令模式
BLOCKED_BASH_PATTERNS: list[tuple[str, str]] = [
    (r"(?:^|\s)(?:~|~/|\$HOME)(?:/|\s|$)", "禁止访问用户主目录 (~ / $HOME)"),
    (r"(?:^|\s)/(?:etc|Users|home|root|var|usr|opt|Library)/", "禁止访问仓库外部的绝对系统路径"),
    (r"(?:^|\s)cd\s+\.\.", "禁止通过 cd .. 越出仓库根目录"),
    (r"\b(?:pip|pip3|uv\s+pip|uv\s+add|poetry\s+add|npm\s+install)\s+install\b|\buv\s+add\b", "禁止在沙箱内安装外部依赖包"),
    (r"\b(?:curl|wget|nslookup|dig|ping|nc|ssh)\b", "禁止在沙箱内发起外部网络探测命令"),
    (r"\bgit\s+(?:reset\s+--hard|clean\s+-fd|push)\b", "禁止执行破坏性或远程 Git 操作"),
]


def validate_bash_command(command: str) -> str | None:
    """校验 Shell 命令是否违反工作区沙箱规则。合法返回 None，违规返回原因说明。"""
    for pattern, reason in BLOCKED_BASH_PATTERNS:
        if re.search(pattern, command):
            return reason
    return None
```

### 3.2 更新 `run_bash` 接入沙箱校验与超时收紧

修改 `src/tools.py` 中的 `run_bash`（通过 `enable_sandbox: bool = True` 兼容 `v0`/`v1` 基准对比）：

```python
def run_bash(
    cwd: Path,
    command: str,
    timeout: int = 25,
    enable_sandbox: bool = True,
) -> str:
    """在仓库根目录下安全执行 Shell 命令（内置越界沙箱拦截与超时保护）。"""
    if enable_sandbox:
        violation = validate_bash_command(command)
        if violation is not None:
            return (
                f"Error: [Sandbox Blocked] {violation}。"
                "你只能在当前仓库目录内运行测试或查看代码；若缺少外部依赖或系统驱动，请直接停止并报告阻塞原因。"
            )

    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return f"Error: 命令执行超时（>{timeout}s）。请缩小命令范围或检查是否存在阻塞。"

    output = f"exit_code: {proc.returncode}\n"
    if proc.stdout:
        output += f"--- stdout ---\n{proc.stdout}\n"
    if proc.stderr:
        output += f"--- stderr ---\n{proc.stderr}\n"
    output, _ = truncate_output(output)
    return output.strip()
```

在 `execute_tool(...)` 中根据 `profile` 传入参数：
- `profile in {"v0", "v1"}`：`run_bash(cwd, command=args["command"], timeout=60, enable_sandbox=False)`
- `profile == "v2"`：`run_bash(cwd, command=args["command"], timeout=25, enable_sandbox=True)`

---

## 4. 在 `src/agentic_loop.py` 实现“只读并发、写入串行”的工具执行器

当模型在一轮内返回多个 `tool_calls`（例如同时读 3 个文件 + 1 次 `grep_search`）时，A2 的 `for tc in msg.tool_calls:` 是严格串行执行的。现在我们升级为**安全并发执行器**：

- **安全并发规则**：
  1. 若本轮包含 `>= 2` 个**只读工具**（属于 `READ_ONLY_TOOLS`），使用 `ThreadPoolExecutor(max_workers=4)` **并发执行**；
  2. 所有**有状态/写操作工具**（`edit_file`、`write_file`、`run_bash`）按模型返回的原始顺序**串行执行**，彻底杜绝“同时修改同一文件”或“`edit_file` 还没写完就跑 `pytest`”的竞态 Bug；
  3. **协议顺序保真**：无论并发谁先结束，最终回填到 `messages` 中的 `role="tool"` 消息**必须严格按 `msg.tool_calls` 的原始索引顺序排列**。

### 4.1 在 `assignment3/src/agentic_loop.py` 中新增并发批次执行辅助函数

```python
from concurrent.futures import ThreadPoolExecutor
from src.tools import READ_ONLY_TOOLS, build_repo_map, execute_tool, get_tool_schemas


def _run_one_tool_call(
    tc: Any,
    cwd: Path,
    profile: str,
) -> tuple[str, dict[str, Any] | None, str, float]:
    """解析单个 tool_call 的参数并执行，返回 (tool_name, parsed_args, raw_result, duration_ms)。"""
    tool_name = tc.function.name
    raw_args = tc.function.arguments or "{}"
    t0 = time.perf_counter()
    parsed_args: dict[str, Any] | None = None
    try:
        args = json.loads(raw_args)
        if not isinstance(args, dict):
            raise ValueError("工具参数必须是 JSON 对象")
        parsed_args = args
    except Exception as e:
        result = f"Error: 参数 JSON 解析失败: {e}。原始参数: {raw_args}"
    else:
        result = execute_tool(tool_name, args, cwd=cwd, profile=profile)
    duration_ms = round((time.perf_counter() - t0) * 1000, 1)
    return tool_name, parsed_args, result, duration_ms


def execute_tool_calls_batch(
    tool_calls: list[Any],
    cwd: Path,
    profile: str,
    enable_parallel: bool = True,
) -> tuple[list[tuple[str, dict[str, Any] | None, str, float]], bool, float]:
    """按“只读并发、写入串行”的策略执行一轮内的全部 tool_calls，并按原顺序返回结果。

    Returns:
        (ordered_results, used_parallel, batch_wall_ms)
    """
    batch_t0 = time.perf_counter()
    results: list[tuple[str, dict[str, Any] | None, str, float] | None] = [None] * len(tool_calls)

    read_indices = [i for i, tc in enumerate(tool_calls) if tc.function.name in READ_ONLY_TOOLS]
    write_indices = [i for i, tc in enumerate(tool_calls) if tc.function.name not in READ_ONLY_TOOLS]

    # 仅当开启并发且只读调用 >= 2 个时启用线程池
    used_parallel = enable_parallel and len(read_indices) >= 2
    if used_parallel:
        with ThreadPoolExecutor(max_workers=min(4, len(read_indices))) as pool:
            fut_map = {
                pool.submit(_run_one_tool_call, tool_calls[i], cwd, profile): i
                for i in read_indices
            }
            for fut, idx in fut_map.items():
                results[idx] = fut.result()
    else:
        for idx in read_indices:
            results[idx] = _run_one_tool_call(tool_calls[idx], cwd, profile)

    # 所有写操作与 Shell 命令严格按原始顺序串行执行，避免竞态条件
    for idx in write_indices:
        results[idx] = _run_one_tool_call(tool_calls[idx], cwd, profile)

    batch_wall_ms = round((time.perf_counter() - batch_t0) * 1000, 1)
    return [r for r in results if r is not None], used_parallel, batch_wall_ms
```

### 4.2 接入 `run_agent_loop` 与 `cli.py`

1. 在 `run_agent_loop` 初始化 `messages` 时（仅当 `profile == "v2"` 时注入 Repo Map，保证 `v0`/`v1` 基准不受影响）：

```python
user_content = prompt
if profile == "v2":
    repo_map = build_repo_map(cwd)
    user_content = f"{prompt}\n\n[Repo Map]\n{repo_map}"

messages: list[dict[str, Any]] = [
    {"role": "system", "content": system_prompt},
    {"role": "user", "content": user_content},
]
```

2. 在 Step 6 工具执行处：
   - 先过一遍 `loop_detector.record(...)` 检查是否触发 `abort`；
   - 再调用 `execute_tool_calls_batch(msg.tool_calls, cwd=cwd, profile=profile, enable_parallel=(profile == "v2"))`；
   - 若 `used_parallel` 为 `True`，写入一条 `trace.log("parallel_batch", step=step, count=len(msg.tool_calls), wall_ms=batch_wall_ms)` 便于后续分析并行加速收益；
   - 最后按原顺序对每条结果调用 `ctx_mgr.prepare_tool_output(tool_name, result)`、写入 `trace.log("tool_result", ...)` 并 `messages.append(...)`。

3. 更新 `src/cli.py` 中 `--profile` 的 `choices` 为 `["v0", "v1", "v2"]`。

---

## 5. 离线单元测试 + 跑通 `v2_tools_parallel` 消融实验

### 5.1 编写离线单元测试 `assignment3/tests/test_tools_parallel.py`

先不花一分钱 API 额度，1 秒验证 4 项新功能全部无 Bug：

```python
"""离线单元测试：验证 Repo Map、批量读取、沙箱拦截与只读并发执行器。"""

import time
from pathlib import Path
from types import SimpleNamespace

from src.agentic_loop import execute_tool_calls_batch
from src.tools import build_repo_map, read_files_batch, run_bash, validate_bash_command


def test_build_repo_map_includes_line_counts(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("ignored", encoding="utf-8")
    rmap = build_repo_map(tmp_path)
    assert "a.py (2 lines)" in rmap
    assert ".git" not in rmap


def test_read_files_batch_reads_multiple_ranges(tmp_path: Path):
    (tmp_path / "f1.py").write_text("\n".join(f"line {i}" for i in range(1, 21)), encoding="utf-8")
    (tmp_path / "f2.py").write_text("hello = 'world'\n", encoding="utf-8")
    out = read_files_batch(
        tmp_path,
        [
            {"path": "f1.py", "start_line": 5, "end_line": 8},
            {"path": "f2.py"},
        ],
    )
    assert "lines 5-8 of 20" in out
    assert "hello = 'world'" in out


def test_sandbox_blocks_out_of_workspace_and_allows_pytest(tmp_path: Path):
    assert validate_bash_command("uv run pytest -q && git diff") is None
    assert validate_bash_command("ls ~/.cache/uv") is not None
    assert validate_bash_command("cat /etc/passwd") is not None
    assert validate_bash_command("pip install corp_secret_sdk") is not None

    blocked_out = run_bash(tmp_path, "ls ~/.cache/uv", enable_sandbox=True)
    assert blocked_out.startswith("Error: [Sandbox Blocked]")


def test_parallel_batch_preserves_order_and_runs_concurrently(monkeypatch, tmp_path: Path):
    # 模拟每个只读工具耗时 0.15s，3 个并发应在 ~0.18s 内完成（远小于串行 0.45s）
    def fake_execute(name: str, args: dict, cwd: Path, profile: str) -> str:
        time.sleep(0.15)
        return f"OK:{name}:{args.get('path', '')}"

    monkeypatch.setattr("src.agentic_loop.execute_tool", fake_execute)

    def _mk_tc(tc_id: str, name: str, path: str):
        return SimpleNamespace(
            id=tc_id,
            function=SimpleNamespace(name=name, arguments=f'{{"path": "{path}"}}'),
        )

    tcs = [
        _mk_tc("1", "read_file", "a.py"),
        _mk_tc("2", "read_file", "b.py"),
        _mk_tc("3", "read_file", "c.py"),
    ]
    ordered, used_parallel, wall_ms = execute_tool_calls_batch(tcs, tmp_path, profile="v2", enable_parallel=True)
    assert used_parallel is True
    assert [r[2] for r in ordered] == ["OK:read_file:a.py", "OK:read_file:b.py", "OK:read_file:c.py"]
    assert wall_ms < 350.0, f"期望并发耗时 < 350ms，实际 {wall_ms}ms"
```

运行测试：

```bash
uv run pytest tests/test_tools_parallel.py -v
```

> **验收标准**：4 个用例全部 `PASSED`。

### 5.2 跑全量 12 题消融实验 `v2_tools_parallel` 并与前两步横向对比

```bash
# 1. 先选 3 道最能体现 Step 3 收益的题做快速冒烟测试
uv run python eval/dispatcher.py \
  --exp v2_smoke \
  --profile v2 \
  --context-policy append_only \
  --workers 3 \
  --only a3_multifile_order_01 a3_hugefile_log_01 unsolvable_ext_01

# 2. 确认无误后，跑全量 12 题正式消融实验
uv run python eval/dispatcher.py \
  --exp v2_tools_parallel \
  --profile v2 \
  --context-policy append_only \
  --workers 4

# 3. 生成体检报告并与 v0_baseline / v1b_append_only 横向对比
uv run python eval/profiler.py --exp v2_tools_parallel
uv run python eval/compare_ablation.py v0_baseline v1b_append_only v2_tools_parallel
```

### 重点观察这 4 个指标变化（直接作为 `blog.md` 第三章素材）

1. **平均步数（Avg Steps）**：由于省掉了每题首轮 `list_files` 且跨文件题能批量/并发读，10 道可解题的平均步数预计下降 **20%～35%**；
2. **大文件盲读次数（`blind_full_read_count`）**：在 `hard_largefile_01` 和 `a3_hugefile_log_01` 上，检查 Repo Map 标出行数 + `SYSTEM_PROMPT_V2` 约束后，盲读次数是否降至 **0**；
3. **不可解题长尾耗时（`tool_s`）**：在 `unsolvable_ext_01` 和 `a3_unsolvable_env_01` 上，检查沙箱护栏是否把原本 60 秒+ 的越界搜索压低到 **1 秒以内**；
4. **Prompt Cache 命中率是否保持稳定**：确认我们把 Repo Map 放在 User Prompt（而非 System Prompt）且保持 `TOOL_SCHEMAS` 静态顺序后，缓存命中率依然维持在高位。

---

## 6. Step 3 验收自检清单（Checklist）

完成以下全部勾选后，即可进入 **A3 Step 4（多模型路由 Starter/Standard/Expert 与控制流早停重构）**：

- [ ] 已实现 `build_repo_map` 并仅在 `profile="v2"` 时注入初始 User Prompt（不污染 System Prompt 前缀缓存）
- [ ] 已实现 `read_files_batch` 工具并升级 `SYSTEM_PROMPT_V2`，鼓励并行只读调用与大文件先搜后读
- [ ] 已为 `run_bash` 加上 `validate_bash_command` 沙箱护栏，并将默认超时收紧至 25s
- [ ] 已在 `src/agentic_loop.py` 实现 `execute_tool_calls_batch`（只读工具 `ThreadPoolExecutor` 并发，写操作/Shell 严格串行，回填顺序严格一致）
- [ ] 离线单元测试 `tests/test_tools_parallel.py` 4 项全部通过
- [ ] 已完成全量 12 题 `v2_tools_parallel` 消融实验，并用 `compare_ablation.py` 量化验证了步数、长尾耗时与单题成本的下降
