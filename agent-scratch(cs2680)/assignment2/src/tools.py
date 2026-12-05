"""Mads-Loop 核心工具集（声明层 Schema + 本地执行层）。

本模块采用 OpenAI Function Calling 标准的两层结构：
1. 声明层（TOOL_SCHEMAS）：以 JSON Schema 形式描述工具名、功能与参数约束，
   随每次请求发送给 LLM，指导模型生成结构化的 tool_calls。
2. 执行层（各工具函数 + execute_tool）：在目标仓库目录（cwd）内安全执行工具调用，
   并将结果统一格式化为字符串（Observation）回填给模型。
"""

from __future__ import annotations

import difflib
import os
import subprocess
from pathlib import Path
from typing import Any

# ==============================================================================
# 1. 工具声明层：发给 LLM 的 JSON Schema 列表
#    每个条目必须符合 OpenAI tools API 的 {"type": "function", "function": {...}} 格式
# ==============================================================================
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
                # path 为可选参数，不传时默认列出仓库根目录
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
            "description": "在仓库中按关键词搜索文本，返回匹配的 文件路径:行号:内容，可选返回前后上下文行。",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "要搜索的关键词或正则"},
                    "path": {"type": "string", "description": "限定搜索的子目录或文件，默认为 '.'"},
                    "context_lines": {
                        "type": "integer",
                        "description": "每条匹配前后额外展示的上下文行数（默认 0，建议 0~3）",
                    },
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
            "name": "write_file",
            "description": "创建新文件或完整覆盖写入文件内容（自动创建缺失的父目录）。新建模块时优先使用本工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "相对仓库根目录的文件路径"},
                    "content": {"type": "string", "description": "要写入的完整文件内容"},
                },
                "required": ["path", "content"],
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

# 遍历目录时自动跳过的噪声目录，既节省 Token 又避免暴露无关构建产物
IGNORE_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache"}

# 各工具的必填参数声明，用于在执行前做统一参数校验，向模型返回可读的缺参提示
REQUIRED_ARGS_V0: dict[str, tuple[str, ...]] = {
    "list_files": (),
    "read_file": ("path",),
    "grep_search": ("pattern",),
    "edit_file": ("path", "old_str", "new_str"),
    "run_bash": ("command",),
}

REQUIRED_ARGS: dict[str, tuple[str, ...]] = {
    **REQUIRED_ARGS_V0,
    "write_file": ("path", "content"),
}


def get_tool_schemas(profile: str = "v1") -> list[dict[str, Any]]:
    """根据 Harness 配置版本返回发给模型的工具 Schema 列表。

    - v0: 仅包含初始 5 个基础工具（无 write_file，且 grep_search 不暴露 context_lines）
    - v1: 包含全部 6 个工具及增强参数
    """
    if profile != "v0":
        return TOOL_SCHEMAS
    v0_schemas: list[dict[str, Any]] = []
    for item in TOOL_SCHEMAS:
        name = item["function"]["name"]
        if name == "write_file":
            continue
        if name == "grep_search":
            v0_schemas.append(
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
                }
            )
            continue
        v0_schemas.append(item)
    return v0_schemas


def truncate_output(
    text: str,
    max_chars: int = 8000,
    head_chars: int = 3000,
    tail_chars: int = 4000,
) -> tuple[str, bool]:
    """对超长工具输出执行“头尾保留”截断，兼顾开头上下文与末尾关键报错堆栈。

    在真实仓库运行 pytest 或编译构建时，前几千字符往往是环境初始化与通过的用例，
    而最关键的 FAILED 汇总与 Traceback 通常在输出末尾；直接截取前段会丢掉报错现场。

    Args:
        text: 原始工具输出文本。
        max_chars: 触发截断的最大字符阈值。
        head_chars: 截断时保留的开头字符数。
        tail_chars: 截断时保留的末尾字符数。

    Returns:
        二元组 (处理后的文本, 是否发生了截断)。
    """
    if len(text) <= max_chars:
        return text, False
    omitted = len(text) - head_chars - tail_chars
    head = text[:head_chars]
    tail = text[-tail_chars:]
    truncated = (
        f"{head}\n\n"
        f"... [已省略中间 {omitted} 个字符；如需查看完整内容请缩小命令输出范围或分段读取] ...\n\n"
        f"{tail}"
    )
    return truncated, True


# ==============================================================================
# 2. 安全路径校验与各具体工具实现
# ==============================================================================
def _safe_path(cwd: Path, rel_path: str) -> Path:
    """将相对路径安全地解析到 cwd 内部，防止目录穿越（如 ../../etc/passwd）。

    Args:
        cwd: 目标代码仓库的根目录。
        rel_path: 模型传入的相对路径字符串。

    Returns:
        校验通过后的绝对路径 Path 对象。

    Raises:
        ValueError: 当解析后的路径落在 cwd 之外时抛出。
    """
    target = (cwd / rel_path).resolve()
    root = cwd.resolve()
    # 既允许目标本身等于根目录，也允许目标位于根目录的子路径下；否则视为越界
    if target != root and root not in target.parents:
        raise ValueError(f"路径越界，禁止访问仓库外部: {rel_path}")
    return target


def list_files(cwd: Path, path: str = ".") -> str:
    """递归列出指定目录下的文件相对路径，最多返回 200 条。

    Args:
        cwd: 仓库根目录。
        path: 相对根目录的起始路径，默认 '.'。

    Returns:
        换行分隔的文件路径列表字符串，或错误/空目录提示。
    """
    target = _safe_path(cwd, path)
    if not target.exists():
        return f"Error: 路径不存在: {path}"
    if target.is_file():
        return str(target.relative_to(cwd.resolve()))

    results: list[str] = []
    for root, dirs, files in os.walk(target):
        # 原地修改 dirs 列表（切片赋值），os.walk 将不再递归进入被过滤的目录
        dirs[:] = sorted(d for d in dirs if d not in IGNORE_DIRS)
        for f in sorted(files):
            rel = (Path(root) / f).relative_to(cwd.resolve())
            results.append(str(rel))
            # 防止超大仓库一次性吐出数千个文件路径撑爆上下文
            if len(results) >= 200:
                results.append("... (结果超过 200 条已截断)")
                return "\n".join(results)
    return "\n".join(results) if results else "(空目录)"


def read_file(
    cwd: Path,
    path: str,
    start_line: int = 1,
    end_line: int = 200,
    show_remaining_hint: bool = True,
) -> str:
    """按 1-based 行号范围读取文件，并在每行前附加行号。

    Args:
        cwd: 仓库根目录。
        path: 相对仓库根目录的文件路径。
        start_line: 起始行号（从 1 开始，含边界）。
        end_line: 结束行号（含边界，默认 200 以限制单次读取 Token 量）。
        show_remaining_hint: 未读到文件末尾时是否附加剩余行与续读行号提示（v1 开启，v0 关闭）。

    Returns:
        带文件头与行号前缀的文本内容，或错误提示。
    """
    target = _safe_path(cwd, path)
    if not target.is_file():
        return f"Error: 文件不存在: {path}"
    # errors="replace" 避免遇到非 UTF-8 字节时直接抛 UnicodeDecodeError
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    total = len(lines)
    # 边界钳制：保证 start >= 1，且 start <= end <= total
    start = max(1, start_line)
    end = min(total, max(start, end_line))
    # 统一格式化为 "行号 | 原文"，方便模型定位报错行并在后续精准调用 edit_file
    numbered = [f"{i:4d} | {lines[i - 1]}" for i in range(start, end + 1)]
    header = f"File: {path} (lines {start}-{end} of {total})"
    result = header + "\n" + "\n".join(numbered)
    # 若文件后半段仍有未读内容，显式提示剩余行数与下一次读取的起始行号，减少大文件遗漏
    if show_remaining_hint and end < total:
        result += (
            f"\n... (文件共 {total} 行，剩余 {total - end} 行，"
            f"可指定 start_line={end + 1} 继续读取)"
        )
    return result


def grep_search(cwd: Path, pattern: str, path: str = ".", context_lines: int = 0) -> str:
    """在指定目录或文件中递归搜索文本匹配行，支持返回前后上下文行。

    Args:
        cwd: 仓库根目录。
        pattern: 搜索关键词或基础正则表达式。
        path: 限定搜索范围的相对路径，默认 '.'。
        context_lines: 每条匹配前后附加的上下文行数（限制在 0~5 之间）。

    Returns:
        最多前 50 行的“相对路径:行号:匹配行内容”结果字符串。
    """
    target = _safe_path(cwd, path)
    if not target.exists():
        return f"Error: 路径不存在: {path}"
    ctx = max(0, min(5, int(context_lines)))
    cmd = ["grep", "-rn", "--exclude-dir=.git", "--exclude-dir=__pycache__"]
    if ctx > 0:
        cmd.extend(["-C", str(ctx)])
    cmd.extend([pattern, str(target)])

    # 设置 15s 超时防止正则回溯或大目录卡死
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    # grep 约定：返回码 0 表示有匹配，1 表示无匹配，>=2 才是真正的执行错误
    if proc.returncode not in (0, 1):
        return f"Error: grep 执行失败: {proc.stderr.strip()}"
    lines = proc.stdout.splitlines()
    if not lines:
        return "(无匹配结果)"
    # 去掉绝对路径前缀，只暴露相对路径，既简洁又减少 Token 消耗
    root_prefix = str(cwd.resolve()) + os.sep
    cleaned = [line.replace(root_prefix, "", 1) for line in lines[:50]]
    if len(lines) > 50:
        cleaned.append(f"... (共 {len(lines)} 行，仅展示前 50 行)")
    return "\n".join(cleaned)


def _find_closest_snippet(lines: list[str], old_str: str) -> str:
    """当 edit_file 找不到精确匹配时，定位最相近的行并返回附近 ±3 行带行号上下文。"""
    anchor = next((ln.strip() for ln in old_str.splitlines() if ln.strip()), "")
    if not anchor or not lines:
        return ""
    stripped_lines = [ln.strip() for ln in lines]
    matches = difflib.get_close_matches(anchor, stripped_lines, n=1, cutoff=0.45)
    if not matches:
        return ""
    idx = stripped_lines.index(matches[0])
    start = max(0, idx - 3)
    end = min(len(lines), idx + 4)
    snippet = "\n".join(f"{i + 1:4d} | {lines[i]}" for i in range(start, end))
    return f"\n最相近的原文片段（供核对缩进与内容）：\n{snippet}"


def edit_file(
    cwd: Path,
    path: str,
    old_str: str,
    new_str: str,
    show_closest_hint: bool = True,
) -> str:
    """使用唯一字符串匹配的方式精准修改文件内容。

    相比整文件覆写，局部替换能大幅减少输出 Token 并降低模型改丢无关代码的风险；
    强制要求 old_str 唯一出现，并在匹配失败时按需返回最相近的带行号片段协助自纠。

    Args:
        cwd: 仓库根目录。
        path: 相对仓库根目录的文件路径。
        old_str: 待替换的原始文本片段。
        new_str: 替换后的新文本片段。
        show_closest_hint: 未找到匹配时是否附带 difflib 相近片段提示（v1 开启，v0 关闭）。

    Returns:
        操作成功提示或带上下文线索的错误提示。
    """
    target = _safe_path(cwd, path)
    if not target.is_file():
        return f"Error: 文件不存在: {path}"
    content = target.read_text(encoding="utf-8")
    count = content.count(old_str)
    if count == 0:
        lines = content.splitlines()
        hint = _find_closest_snippet(lines, old_str) if show_closest_hint else ""
        return (
            f"Error: 未在 {path}（共 {len(lines)} 行）中找到 old_str，"
            f"请先核对原文、缩进与换行符。{hint}"
        )
    if count > 1:
        return f"Error: old_str 在 {path} 中匹配到 {count} 处，请提供更多上下文使其唯一。"
    # count == 1 时执行单次精确替换并写回磁盘
    updated = content.replace(old_str, new_str, 1)
    target.write_text(updated, encoding="utf-8")
    return f"OK: 已成功更新 {path}。"


def write_file(cwd: Path, path: str, content: str) -> str:
    """创建新文件或覆盖写入完整文件内容（自动创建缺失父目录）。

    Args:
        cwd: 仓库根目录。
        path: 相对仓库根目录的目标文件路径。
        content: 要写入的完整文本内容。

    Returns:
        写入成功提示（含写入行数）。
    """
    target = _safe_path(cwd, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    line_count = len(content.splitlines())
    return f"OK: 已写入 {path}（共 {line_count} 行）。"


def run_bash(cwd: Path, command: str, timeout: int = 60) -> str:
    """在仓库根目录下执行任意 Shell 命令并返回退出码与输出。

    Args:
        cwd: 命令执行的工作目录（仓库根目录）。
        command: 要执行的 Shell 命令字符串（如 'pytest'、'git diff'）。
        timeout: 命令最大执行秒数（默认 60s，适应真实仓库的测试耗时）。

    Returns:
        包含 exit_code、stdout、stderr 的汇总文本（超长时按头尾保留截断）。
    """
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            # 必须设置超时，防止交互式命令或死循环测试永久阻塞 Agent Loop
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return f"Error: 命令执行超时（>{timeout}s）。"

    # 显式返回 exit_code，帮助模型准确判断测试/构建是否成功
    output = f"exit_code: {proc.returncode}\n"
    if proc.stdout:
        output += f"--- stdout ---\n{proc.stdout}\n"
    if proc.stderr:
        output += f"--- stderr ---\n{proc.stderr}\n"
    # 头尾保留截断：防止单次测试日志撑爆上下文，同时保留末尾关键的失败堆栈与汇总
    output, _ = truncate_output(output)
    return output.strip()


# ==============================================================================
# 3. 工具统一分发入口
# ==============================================================================
def execute_tool(name: str, args: dict[str, Any], cwd: Path, profile: str = "v1") -> str:
    """根据工具名称将调用路由到对应的本地执行函数，并统一完成参数校验与异常兜底。

    Args:
        name: 模型请求的 tool_call 函数名。
        args: 已解析的 JSON 参数字典。
        cwd: 目标仓库根目录。
        profile: Harness 版本（'v0' 使用基准工具集与提示，'v1' 使用增强工具集）。

    Returns:
        工具执行结果字符串（正常输出或以 'Error:' 开头的错误信息）。
    """
    is_v0 = profile == "v0"
    required_map = REQUIRED_ARGS_V0 if is_v0 else REQUIRED_ARGS

    # 前置校验 1：检查工具名是否在当前 profile 允许的白名单中
    if name not in required_map:
        return f"Error: 未知工具名 '{name}'。可用工具: {', '.join(required_map.keys())}"

    # 前置校验 2：检查必填参数是否齐全且非 None，避免抛出冰冷的 KeyError
    missing = [k for k in required_map[name] if k not in args or args[k] is None]
    if missing:
        return f"Error: 工具 '{name}' 缺少必填参数: {', '.join(missing)}。请检查工具 Schema 后重试。"

    try:
        if name == "list_files":
            return list_files(cwd, path=args.get("path", "."))
        if name == "read_file":
            return read_file(
                cwd,
                path=args["path"],
                start_line=int(args.get("start_line", 1)),
                end_line=int(args.get("end_line", 200)),
                show_remaining_hint=not is_v0,
            )
        if name == "grep_search":
            return grep_search(
                cwd,
                pattern=args["pattern"],
                path=args.get("path", "."),
                context_lines=0 if is_v0 else int(args.get("context_lines", 0)),
            )
        if name == "edit_file":
            return edit_file(
                cwd,
                path=args["path"],
                old_str=args["old_str"],
                new_str=args["new_str"],
                show_closest_hint=not is_v0,
            )
        if name == "write_file":
            return write_file(cwd, path=args["path"], content=args["content"])
        if name == "run_bash":
            return run_bash(cwd, command=args["command"])
        return f"Error: 未知工具名 '{name}'"
    except Exception as e:
        # 核心容错原则：绝不让工具异常（如路径越界 ValueError、类型转换失败等）
        # 直接打崩整个 Agent Loop，而是把错误信息作为 Observation 返给模型让其自纠
        return f"Error: 工具 {name} 执行异常: {type(e).__name__}: {e}"