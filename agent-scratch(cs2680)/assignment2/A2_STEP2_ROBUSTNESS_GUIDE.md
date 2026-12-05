# A2 Step 2 详细实操指南：补齐工程鲁棒性、上下文控制与标准日志

> 目标：把 Step 1 的“玩具循环”升级为能扛住真实仓库任务的生产级 Harness——补齐**头尾保留截断、API 指数退避重试、重复死循环检测、旧上下文折叠，以及逐行实时落盘的 `.jsonl` 标准轨迹日志（`--log`）**。

```text
                       ┌────────────────────────────────────────────────────┐
                       │             madsLoop (Step 2 增强版)               │
                       │                                                    │
  --log / --task-id ──►│  1. LLM 调用 ◄── 指数退避重试 (429 / 5xx / 超时)    │
                       │  2. 上下文安全阀 ◄── 旧长工具输出自动折叠           │
                       │  3. 工具执行 ◄── 参数校验 + 超时 + 头尾保留截断     │
                       │  4. 死循环守卫 ◄── 连续重复调用检测与打断提示       │
                       └────────────────────────┬───────────────────────────┘
                                                │ 每步实时 append + flush
                                                ▼
                                 madsLoop_logs/<task_id>.jsonl
```

下面按 **7 个小步**手把手改造，每一步都可以独立验证。

---

## 1. 先对齐包导入路径与 Step 2 文件规划

你的代码当前位于标准 `src` 布局目录 `assignment2/src/assignment2/` 下。开始 Step 2 前，请先确保模块间使用统一包名导入（避免 `ModuleNotFoundError: No module named 'src'`）：

- `agentic_loop.py` 中：改为 `from assignment2.prompts import SYSTEM_PROMPT` 和 `from assignment2.tools import TOOL_SCHEMAS, execute_tool`
- `cli.py` 中：改为 `from assignment2.agentic_loop import run_agent_loop`
- 启动命令统一为：`uv run python -m assignment2.cli ...`

Step 2 新增 1 个日志模块和 1 个自测文件，最终结构如下：

```text
assignment2/
├── src/assignment2/
│   ├── prompts.py          # System Prompt
│   ├── tools.py            # [改造] 头尾保留截断、更友好的错误提示、可配超时
│   ├── logger.py           # [新增] 标准 JSONL 轨迹日志记录器（TraceLogger）
│   ├── agentic_loop.py     # [改造] API 重试、死循环检测、上下文折叠、日志埋点
│   └── cli.py              # [改造] 新增 --log / --log-dir / --task-id 参数
├── tests/
│   └── test_step2.py       # [新增] 零 API 费用的鲁棒性单元测试
└── madsLoop_logs/          # 运行时自动生成的 .jsonl 轨迹目录
```

先创建新增的空文件：

```bash
cd assignment2
mkdir -p tests madsLoop_logs
touch src/assignment2/logger.py tests/test_step2.py
```

---

## 2. 升级工具截断与容错能力（`src/assignment2/tools.py`）

### 为什么要改“头尾保留截断”？
Step 1 里 `run_bash` 只保留前 8000 字符。但在真实仓库跑 `pytest` 或编译构建时，**前面几千行往往是环境初始化和通过的用例，真正致命的 `FAILED` 摘要与 Traceback 全在末尾**！直接截掉末尾会让 Agent 完全看不到报错原因。

### 2.1 在 `tools.py` 中新增通用截断函数 `truncate_output`

在 `tools.py` 顶部合适位置加入：

```python
def truncate_output(text: str, max_chars: int = 8000, head_chars: int = 3000, tail_chars: int = 4000) -> tuple[str, bool]:
    """对超长工具输出执行“头尾保留”截断，保留开头上下文和末尾关键报错堆栈。

    Returns:
        (处理后的文本, 是否发生了截断)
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
```

### 2.2 改造 `run_bash` 与 `execute_tool`

1. 把 `run_bash` 末尾的硬截断替换为调用 `truncate_output(output)`，并将默认超时放宽到 `timeout: int = 60`（真实项目跑单测常超过 30 秒）。
2. 在 `execute_tool` 中补充**必填参数前置校验**，避免模型漏传字段时只看到冰冷的 `KeyError: 'old_str'`：

```python
REQUIRED_ARGS: dict[str, tuple[str, ...]] = {
    "list_files": (),
    "read_file": ("path",),
    "grep_search": ("pattern",),
    "edit_file": ("path", "old_str", "new_str"),
    "run_bash": ("command",),
}
```

在 `execute_tool(name, args, cwd)` 开头加上：

```python
    if name not in REQUIRED_ARGS:
        return f"Error: 未知工具名 '{name}'。可用工具: {', '.join(REQUIRED_ARGS.keys())}"

    missing = [k for k in REQUIRED_ARGS[name] if k not in args or args[k] is None]
    if missing:
        return f"Error: 工具 '{name}' 缺少必填参数: {', '.join(missing)}。请检查工具 Schema 后重试。"
```

3. **小优化（可选但很实用）**：在 `edit_file` 返回 `count == 0` 报错时，可以把文件总行数和提示信息写得更明确，引导模型用 `read_file` 重新核对行号与缩进。

---

## 3. 编写标准轨迹日志记录器（`src/assignment2/logger.py`）

CS2680 A2 要求通过 `--log` 将运行轨迹按严格 Schema 写入 `madsLoop_logs/`。设计日志器时有 3 条黄金原则：
1. **逐行实时落盘 + `flush()`**：每发生一个事件立刻写入一行 JSON 并刷新磁盘，哪怕中途进程被 `Ctrl+C` 或崩溃，现场也不会丢。
2. **字段固定、机器可解析**：每行都有 `event_type` 和 ISO 时间戳 `ts`，方便后续 Step 3 的批量指标统计脚本直接读取。
3. **易于对接 A1 `Mads-Lens`**：保留 `step`、`tool_call_id`、`usage`（含 `cached_tokens`）和完整 `output`，后续写个 20 行转换脚本就能直接在 A1 前端回放。

在 `src/assignment2/logger.py` 中写入：

```python
"""标准 JSONL 轨迹日志记录器（TraceLogger）。

按 NDJSON（每行一条独立 JSON）格式实时记录一次 Agent 运行的完整生命周期：
  - run_start:    任务元数据（task_id、model、cwd、prompt、max_steps）
  - llm_response: 每轮模型输出、tool_calls、耗时与 Token 明细
  - tool_result:  每次工具执行的入参、结果、耗时、是否截断、是否报错
  - loop_guard:   触发死循环保护或上下文折叠等 Harness 内部事件
  - run_end:      最终状态、总步数、总耗时与累计 Token 汇总
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TraceLogger:
    """将 Agent 运行事件逐行追加写入 .jsonl 文件。enabled=False 时为空操作（No-op）。"""

    def __init__(self, log_path: Path | None = None) -> None:
        self.log_path = log_path
        self._fp = None
        if self.log_path is not None:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            # 行缓冲 + utf-8，确保中文可读且实时落盘
            self._fp = self.log_path.open("a", encoding="utf-8")

    def log(self, event_type: str, **payload: Any) -> None:
        """写入单条结构化事件并立即 flush。"""
        if self._fp is None:
            return
        record = {
            "ts": _utc_now(),
            "event_type": event_type,
            **payload,
        }
        self._fp.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._fp.flush()

    def close(self) -> None:
        if self._fp is not None:
            self._fp.close()
            self._fp = None

    def __enter__(self) -> TraceLogger:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
```

---

## 4. 在核心循环中加入 3 大工程护栏（`src/assignment2/agentic_loop.py`）

这一步是 Step 2 的核心。我们在 `agentic_loop.py` 中新增 3 个独立的辅助能力，再集成进 `run_agent_loop()`：

### 4.1 API 指数退避重试（`call_llm_with_retry`）

批量跑评测时，API 偶尔返回 `429 Rate Limit`、`502/503` 或连接超时非常常见。用指数退避 + 随机抖动（jitter）自动恢复：

```python
import random
import time
from openai import APIConnectionError, APIStatusError, APITimeoutError, RateLimitError

RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}


def call_llm_with_retry(
    client: OpenAI,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    max_retries: int = 4,
    base_delay: float = 1.5,
):
    """带指数退避与抖动的 LLM API 调用，自动处理限流与临时网络/服务端故障。"""
    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tools,
            )
        except (RateLimitError, APIConnectionError, APITimeoutError) as e:
            last_err = e
        except APIStatusError as e:
            if e.status_code not in RETRYABLE_STATUS_CODES:
                raise  # 400 / 401 / 404 等客户端错误重试无意义，直接抛出
            last_err = e

        if attempt == max_retries:
            break
        # 指数退避 + 0~1s 随机抖动，避免多任务并发时同时重试造成“惊群效应”
        sleep_s = base_delay * (2 ** attempt) + random.uniform(0, 1.0)
        print(f"[Retry] API 请求失败 ({type(last_err).__name__})，{sleep_s:.1f}s 后进行第 {attempt + 1}/{max_retries} 次重试...")
        time.sleep(sleep_s)

    raise RuntimeError(f"LLM API 连续重试 {max_retries} 次后仍失败: {last_err}") from last_err
```

### 4.2 重复死循环检测器（`LoopDetector`）

弱一点或卡壳的模型经常连续 3～5 轮执行一模一样的命令（比如反复 `edit_file` 传错的 `old_str` 或反复读同一段文件）。我们用滑动指纹检测并及时注入打断提示：

```python
class LoopDetector:
    """检测 Agent 是否陷入连续重复调用相同工具与参数的死循环。"""

    def __init__(self, warn_threshold: int = 3, abort_threshold: int = 5) -> None:
        self.warn_threshold = warn_threshold
        self.abort_threshold = abort_threshold
        self._last_sig: str | None = None
        self._repeat_count = 0

    def record(self, tool_name: str, raw_args: str) -> str:
        """记录一次工具调用并返回状态: 'ok' | 'warn' | 'abort'。"""
        # 规范化 JSON 字符串（忽略空格/键顺序差异），准确识别实质相同的调用
        try:
            normalized = json.dumps(json.loads(raw_args), sort_keys=True, ensure_ascii=False)
        except Exception:
            normalized = raw_args.strip()
        sig = f"{tool_name}:{normalized}"

        if sig == self._last_sig:
            self._repeat_count += 1
        else:
            self._last_sig = sig
            self._repeat_count = 1

        if self._repeat_count >= self.abort_threshold:
            return "abort"
        if self._repeat_count >= self.warn_threshold:
            return "warn"
        return "ok"
```

使用方式：
- 返回 `"warn"` 时：在本次 `tool_result` 末尾拼接一句强提示：
  `"\n[Harness Warning] 你已连续多次使用完全相同的参数调用该工具，请停止重复尝试，换一种排查思路或工具。"`
- 返回 `"abort"` 时：记录日志 `loop_guard` 事件，直接以 `status="loop_detected"` 终止循环，避免烧光额度。

### 4.3 轻量上下文安全阀（`compact_old_tool_outputs`）

在长任务（15～30 步）中，前几轮读取的大文件内容和旧测试日志会一直留在 `messages` 里，每轮重复计费且可能触达上下文上限。Step 2 先实现一个**无损结构、不丢最近记忆**的轻量安全阀：

```python
def compact_old_tool_outputs(
    messages: list[dict[str, Any]],
    max_total_chars: int = 80_000,
    keep_recent_tools: int = 6,
) -> int:
    """当上下文总字符数超过阈值时，折叠较早的长 tool 输出，仅保留最近 keep_recent_tools 条完整内容。

    Returns:
        本次折叠的消息条数。
    """
    total_chars = sum(len(str(m.get("content", ""))) for m in messages)
    if total_chars <= max_total_chars:
        return 0

    tool_indices = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
    # 只折叠较早的 tool 消息，保留最近几步的完整现场供模型推理
    old_indices = tool_indices[:-keep_recent_tools] if len(tool_indices) > keep_recent_tools else []
    compacted = 0
    for idx in old_indices:
        content = str(messages[idx].get("content", ""))
        if len(content) > 600:
            messages[idx]["content"] = (
                content[:300]
                + f"\n... [历史工具输出已折叠，原长 {len(content)} 字符；如需查看请重新调用工具] ..."
            )
            compacted += 1
    return compacted
```

### 4.4 把上述能力集成进 `run_agent_loop()`

更新 `run_agent_loop` 的签名，增加可选参数 `logger: TraceLogger | None = None` 和 `task_id: str = "manual"`：

1. **循环开始前**：记录 `run_start` 事件，记录全局起始时间 `run_t0 = time.perf_counter()`，初始化 `loop_detector = LoopDetector()` 和 `total_cached_tokens = 0`。
2. **每轮开始时**：
   - 先调用 `compacted = compact_old_tool_outputs(messages)`，若 `compacted > 0`，打印提示并写一条 `logger.log("loop_guard", action="compact_context", step=step, compacted_count=compacted)`。
   - 用 `call_llm_with_retry(...)` 替代原来的直接调用，并记录单轮 LLM 耗时 `llm_ms`。
   - 解析 `cached_tokens`（兼容 OpenAI 的 `response.usage.prompt_tokens_details.cached_tokens`，用 `getattr` 安全取值，避免部分模型无此字段报错）。
   - 写一条 `logger.log("llm_response", step=step, latency_ms=llm_ms, content=..., tool_calls=..., usage=...)`。
3. **执行每个 `tool_call` 时**：
   - 记录工具执行耗时 `tool_ms`。
   - 调用 `guard = loop_detector.record(tool_name, raw_args)`：
     - 若为 `"warn"`，在 `result` 末尾追加打断警告并记录 `loop_guard` 日志；
     - 若为 `"abort"`，记录 `loop_guard` 和 `run_end(status="loop_detected")` 后直接返回。
   - 写一条 `logger.log("tool_result", step=step, tool_call_id=tc.id, tool_name=tool_name, args=..., duration_ms=tool_ms, output_len=len(result), is_error=result.startswith("Error:"), output=result)`。
4. **结束前**：统一记录 `run_end` 事件（含 `status`、`steps`、`total_duration_ms`、三类 Token 总计及 `final_response`），并在返回值中包含 `total_cached_tokens` 和 `total_duration_ms`。

---

## 5. 升级命令行入口（`src/assignment2/cli.py`）

为 `cli.py` 增加日志开关与任务标识参数，方便后续 Step 3 的 `run_task.sh` 直接调用：

```python
parser.add_argument("--log", action="store_true", help="开启结构化 JSONL 轨迹落盘")
parser.add_argument("--log-dir", default="madsLoop_logs", help="日志输出目录（默认 madsLoop_logs）")
parser.add_argument("--task-id", default=None, help="任务标识（用于日志文件名，默认用时间戳）")
```

在启动 `run_agent_loop` 前构造 `TraceLogger`（用 `with` 上下文管理器确保异常退出时文件也会关闭）：

```python
from datetime import datetime
from assignment2.logger import TraceLogger

task_id = args.task_id or datetime.now().strftime("run_%Y%m%d_%H%M%S")
log_path = (Path(args.log_dir) / f"{task_id}.jsonl") if args.log else None

with TraceLogger(log_path) as logger:
    summary = run_agent_loop(
        client=client,
        model=args.model,
        prompt=args.prompt,
        cwd=cwd,
        max_steps=args.max_steps,
        logger=logger,
        task_id=task_id,
    )

if log_path:
    print(f"[Log] 轨迹已保存至: {log_path.resolve()}")
```

---

## 6. 分项自测：先跑零成本单测，再跑端到端实测

### 6.1 编写鲁棒性单元测试（`tests/test_step2.py`）

不花一分钱 API 费用，先把 Step 2 的核心护栏全部测透：

```python
import json
from pathlib import Path
from assignment2.tools import truncate_output, execute_tool
from assignment2.logger import TraceLogger
from assignment2.agentic_loop import LoopDetector, compact_old_tool_outputs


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
```

运行单元测试：

```bash
cd assignment2
uv run pytest tests/test_step2.py -v
```

### 6.2 端到端实测 `--log` 落盘

先把 `toy_repo/stats.py` 恢复成带 Bug 的状态（如果 Step 1 已经修好了，可以手动再埋一个 Bug），然后带 `--log` 运行：

```bash
uv run python -m assignment2.cli \
  --cwd ./toy_repo \
  --task-id toy_stats_01 \
  --log \
  -p "请运行 pytest 检查测试失败情况并修复 stats.py 中的问题，确保所有测试通过。"
```

检查生成的日志文件：

```bash
# 查看共记录了多少条事件以及每条事件的类型
uv run python -c '
import json
from pathlib import Path
for i, line in enumerate(Path("madsLoop_logs/toy_stats_01.jsonl").read_text().splitlines(), 1):
    evt = json.loads(line)
    print(f"{i:2d}. {evt[\"event_type\"]:13s} | step={evt.get(\"step\", \"-\")} | ts={evt[\"ts\"]}")
'
```

**验收标准**：能清晰看到 `run_start` → 多组 `llm_response` + `tool_result` → `run_end`，且每行都是合法 JSON。

---

## 7. 常见坑点排查

- **`response.usage.prompt_tokens_details` 为 `None` 导致 `AttributeError`**：不同模型厂商对缓存 Token 的返回字段不统一，务必写成链式安全读取：
  ```python
  details = getattr(response.usage, "prompt_tokens_details", None)
  cached = getattr(details, "cached_tokens", 0) or 0
  ```
- **把 `tool` 消息直接从 `messages` 中删除导致 API 报 400**：上下文折叠时**只能缩减 `content` 字符串内容，绝对不能删除 `role="tool"` 消息本身**！因为 OpenAI 协议严格要求 `assistant.tool_calls` 中的每个 `id` 在历史里都必须有对应的 `tool` 消息。
- **死循环检测误伤正常分页读取**：`LoopDetector` 比较的是 `(tool_name, normalized_args)`。如果模型先读 `1-200` 行再读 `201-400` 行，参数不同，不会误报；只有连续多次传入完全相同参数才会触发。
- **日志文件中文变成 `\u4e2d\u6587` 难以肉眼排查**：确保 `json.dumps(..., ensure_ascii=False)`。

---

## 8. Step 2 完成自检清单

- [ ] 包导入路径已统一为 `assignment2.*`，可通过 `uv run python -m assignment2.cli` 正常运行
- [ ] 超长工具输出已升级为“头尾保留截断”，保留开头上下文与末尾关键报错堆栈
- [ ] 工具分发层具备未知工具名与必填参数前置校验，异常不会打崩循环
- [ ] LLM 调用已具备指数退避 + 抖动重试，只重试 429/5xx/网络超时，不盲目重试 400/401
- [ ] 具备 `LoopDetector` 重复调用告警与强制终止保护，以及旧工具输出自动折叠安全阀
- [ ] 支持 `--log` 与 `--task-id`，将完整事件流逐行实时写入 `madsLoop_logs/<task_id>.jsonl`
- [ ] `tests/test_step2.py` 单元测试全部通过，端到端实测生成的 `.jsonl` 可正常解析

> **下一步（Step 3 预告）**：围绕现在的 `assignment2.cli --log --task-id ...`，编写 `run_task.sh`（隔离工作区 + 生成 `git diff` Patch）和 `run_all.sh`（批量运行评测集 + 汇总 `patches.json` 与 Pass Rate / Tokens / Cost / Latency 基线表）。
