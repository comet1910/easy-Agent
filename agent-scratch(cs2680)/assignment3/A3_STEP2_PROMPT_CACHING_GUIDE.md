# A3 Step 2 详细实操指南：前缀稳定性与 Prompt Caching 极致优化

> 目标：在不动模型、不改核心工具的前提下，先吃下黑盒 API 优化里**最稳妥、性价比最高的“第一块肥肉”**——通过建立 **Append-Only（只追加、不改写）前缀不变量** 与 **入口工具输出瘦身（Ingress Truncation）**，最大化 Prompt Cache 命中率；并通过严格三组对照实验，亲手验证 CS2680 课堂强调的经典反直觉权衡：**“盲目在原地折叠历史消息（Compaction）往往会击穿前缀缓存，反而让总费用上升、TTFT 变慢”**。

```text
  为什么改写 1 个旧字符会让后续几万 Token 全部缓存失效？

  Turn N-1:  [ System | Tools | User | A1 | T1 (长) | A2 | T2 | A3 | T3 ]  ──► 全部写入 KV-Cache
                                            ▲
  原地折叠:  如果 Turn N 把 T1 改写成 "[已折叠]"（A2 的 compact_old_tool_outputs 做法）
                                            │
  Turn N  :  [ System | Tools | User | A1 | T1' | A2 | T2 | A3 | T3 | A4 | T4 ]
             ├────── 缓存命中 ──────┤├──────────── 全部 Cache Miss（全价重新 Prefill!）────────────┤

  正确做法 (Append-Only + 入口瘦身):
  Turn 1  :  T1 在写入历史前就做好精准裁剪 ──► 写入后永久不可变
  Turn N  :  [ System | Tools | User | A1 | T1 | A2 | T2 | A3 | T3 | A4 | T4 ]
             ├────────────────────────── 90%+ 命中 Prompt Cache (低价 + 极速 TTFT) ──────────┤├─新增─┤
```

下面按 **6 个小步**手把手落地，每一步都可直接验证。

---

## 1. 审计现有代码中的“缓存杀手”（Cache Killers）

在写新代码之前，先对照你从 A2 迁移过来的 `assignment3/src/` 做一次前缀稳定性体检。打开以下 3 个文件检查 4 类常见陷阱：

| 陷阱编号 | 常见“缓存杀手” | 你的 A2 基线现状排查 | 优化原则 |
| :---: | :--- | :--- | :--- |
| **1** | **原地改写历史消息** | `src/agentic_loop.py` 中的 `compact_old_tool_outputs()` 会直接修改早期 `messages[idx]["content"]` | 只要发生一次修改，该位置之后的全部 KV-Cache 失效，下一轮按全价（约 **4 倍** 于缓存价）重算！ |
| **2** | **静态前缀混入动态变量** | 检查 `src/prompts.py`：`SYSTEM_PROMPT_V1` 目前是纯静态字符串（很好，继续保持！） | **严禁**把时间戳、当前步数（`Step 3/20`）、动态文件列表、剩余预算塞进 `messages[0]`（System Prompt）；所有动态提示必须追加到**最新一条消息末尾**。 |
| **3** | **Tool Schema 顺序或内容漂移** | 检查 `src/tools.py`：`get_tool_schemas()` 每次返回固定列表（很好，但后续加工具时切忌用 `set` 遍历或按轮动态增删工具） | 整个会话期间 `tools` 列表必须字节级完全一致（字段名、顺序、描述均不可变）。 |
| **4** | **未在入口截断噪声** | `run_bash` 保留前 3000 + 后 4000 字符（共 7000 字符）；`read_file` 对大文件仍可能一次塞入上万字符 | 既然历史不可变，就必须在**工具结果进入 `messages` 的入口处**按工具类型做精准裁剪，避免脏数据在后续 10 轮里反复“吃复利”。 |

---

## 2. 编写缓存感知上下文管理器 `src/context_manager.py`

我们新建 `assignment3/src/context_manager.py`，集中负责三件事：

1. **前缀哈希审计器（`PrefixStabilityTracker`）**：每次调 LLM 前，对 `messages` 的每一条历史消息计算 SHA-256 指纹，精确检测“是否发生过前缀改写”以及“从第几条消息开始失配”，直接写入轨迹日志，让隐形缓存击穿无所遁形。
2. **工具感知的入口裁剪器（`sanitize_tool_output`）**：在工具结果追加进 `messages` **之前**按工具类型做精准瘦身（例如 `pytest` 输出重点保留失败摘要与最后 Traceback，过滤掉大量 `[DEBUG ...]` 噪声行；`read_file` 超大输出做硬上限保护）。
3. **三种可切换的上下文策略（`ContextPolicy`）**，供 Step 2 做严格三组对照实验：
   - `mutate_old`：复现 A2 原地折叠策略（对照组，故意暴露缓存击穿代价）；
   - `append_only`：**推荐主力策略**——入口精准裁剪 + 历史永久只追加不修改；
   - `threshold_compact`：高阈值整段摘要重置——平时严格 `append_only`，仅当总字符真正逼近硬上限（如 60,000 字符）时，才触发一次结构化 Checkpoint 重置，避免每步反复击穿缓存。

创建 `assignment3/src/context_manager.py`：

```python
"""CS2680 A3 Step 2: 缓存感知上下文管理器（ContextManager）与前缀稳定性审计器。

核心职责：
1. PrefixStabilityTracker: 追踪每轮发给 LLM 的 messages 前缀指纹，精确捕捉任何“原地改写历史”行为。
2. sanitize_tool_output: 工具感知的入口裁剪（Ingress Truncation），在结果写入历史前滤除噪声。
3. ContextManager: 支持三种可切换策略做严格 A/B/C 消融实验：
   - 'mutate_old'        : A2 旧版原地折叠（对照组，用于量化缓存击穿的真实代价）
   - 'append_only'       : 入口精准裁剪 + 历史严格不可变（最大化 Prompt Cache 命中率）
   - 'threshold_compact' : 平时严格 append_only，仅在超高阈值时做一次整段 Checkpoint 重置
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any


def _hash_message(msg: dict[str, Any]) -> str:
    """对单条 OpenAI 消息做确定性 SHA-256 哈希（键名排序，避免字典顺序抖动）。"""
    canonical = json.dumps(msg, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


class PrefixStabilityTracker:
    """每轮调用 LLM 前校验历史前缀是否被意外修改，量化前缀稳定性。"""

    def __init__(self) -> None:
        self._prev_hashes: list[str] = []

    def inspect(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        """对比本轮 messages 与上一轮 messages 的公共前缀长度。

        Returns:
            包含 prev_len / curr_len / stable_prefix_msgs / mutated / first_diff_idx 的审计字典。
        """
        curr_hashes = [_hash_message(m) for m in messages]
        prev_len = len(self._prev_hashes)
        curr_len = len(curr_hashes)

        # 计算从索引 0 开始完全一致的连续消息数
        stable = 0
        for a, b in zip(self._prev_hashes, curr_hashes):
            if a == b:
                stable += 1
            else:
                break

        # 如果上一轮存在消息，且公共一致前缀短于上一轮总长度，说明旧历史被改写或删减了！
        mutated = prev_len > 0 and stable < prev_len
        first_diff_idx = stable if mutated else None

        self._prev_hashes = curr_hashes
        return {
            "prev_len": prev_len,
            "curr_len": curr_len,
            "stable_prefix_msgs": stable,
            "mutated": mutated,
            "first_diff_idx": first_diff_idx,
        }


def sanitize_tool_output(tool_name: str, output: str, max_chars: int = 4500) -> str:
    """入口瘦身（Ingress Truncation）：在写入 messages 之前按工具类型滤除冗余噪声。

    设计原则：
    - 写入历史前一次性裁剪干净，写入后永久不再修改，兼顾“低 Token”与“高 Cache 命中”。
    - 对 run_bash 的 pytest 高噪声输出，自动折叠重复 DEBUG 日志，优先保留 FAILED / Traceback。
    """
    if not output:
        return output

    cleaned = output
    if tool_name == "run_bash":
        # 1. 过滤高频纯调试打印行（例如参数化测试里的 [DEBUG ...] 刷屏）
        lines = cleaned.splitlines()
        debug_lines = [ln for ln in lines if re.search(r"\[DEBUG\b", ln)]
        if len(debug_lines) >= 15:
            kept = [ln for ln in lines if not re.search(r"\[DEBUG\b", ln)]
            cleaned = (
                f"[Ingress Filter: 已折叠 {len(debug_lines)} 行 [DEBUG] 噪声输出]\n"
                + "\n".join(kept)
            )
        # 2. 对仍然过长的命令输出保留头 1200 + 尾 2800（确保末尾 pytest summary 与 Traceback 完整）
        if len(cleaned) > max_chars:
            head_len = 1200
            tail_len = max_chars - head_len
            omitted = len(cleaned) - head_len - tail_len
            cleaned = (
                cleaned[:head_len]
                + f"\n\n... [Ingress Truncation: 已省略中间 {omitted} 字符] ...\n\n"
                + cleaned[-tail_len:]
            )
        return cleaned

    if tool_name == "read_file":
        # 单次 read_file 超过上限时硬截断并提示使用 start_line/end_line 分段读取
        limit = max(max_chars, 5500)
        if len(cleaned) > limit:
            omitted = len(cleaned) - limit
            cleaned = (
                cleaned[:limit]
                + f"\n\n... [Ingress Truncation: 文件输出超长，已截断末尾 {omitted} 字符。"
                "请使用 grep_search 定位行号后配合 read_file(start_line, end_line) 精准读取] ..."
            )
        return cleaned

    # 其他工具（grep_search / list_files / edit_file 等）统一按上限头尾保留
    if len(cleaned) > max_chars:
        half = max_chars // 2
        omitted = len(cleaned) - max_chars
        cleaned = (
            cleaned[:half]
            + f"\n... [Ingress Truncation: 已省略中间 {omitted} 字符] ...\n"
            + cleaned[-half:]
        )
    return cleaned


class ContextManager:
    """统一管理上下文入口裁剪、前缀稳定性校验与可选的历史压缩策略。"""

    def __init__(
        self,
        policy: str = "append_only",
        mutate_threshold_chars: int = 12_000,
        compact_threshold_chars: int = 60_000,
        ingress_max_chars: int = 4500,
    ) -> None:
        if policy not in {"mutate_old", "append_only", "threshold_compact"}:
            raise ValueError(f"不支持的 context policy: {policy}")
        self.policy = policy
        self.mutate_threshold_chars = mutate_threshold_chars
        self.compact_threshold_chars = compact_threshold_chars
        self.ingress_max_chars = ingress_max_chars
        self.tracker = PrefixStabilityTracker()
        self._compaction_count = 0

    def prepare_tool_output(self, tool_name: str, raw_output: str) -> str:
        """工具返回结果后、append 到 messages 前调用。"""
        if self.policy == "mutate_old":
            # 对照组：保持 A2 原样，不做额外入口过滤
            return raw_output
        return sanitize_tool_output(tool_name, raw_output, max_chars=self.ingress_max_chars)

    def before_llm_call(self, messages: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """在每轮调用 LLM 之前执行上下文策略与前缀稳定性审计。

        Returns:
            (audit_info, guard_event):
              - audit_info: PrefixStabilityTracker.inspect 的结果（记录是否破坏前缀）
              - guard_event: 若触发了折叠或整段重置，返回事件详情，否则为 None
        """
        guard_event: dict[str, Any] | None = None

        if self.policy == "mutate_old":
            compacted = self._mutate_old_tools(messages, max_total_chars=self.mutate_threshold_chars)
            if compacted > 0:
                guard_event = {"action": "mutate_old_tools", "compacted_count": compacted}

        elif self.policy == "threshold_compact":
            total_chars = sum(len(str(m.get("content", ""))) for m in messages)
            if total_chars > self.compact_threshold_chars:
                removed = self._checkpoint_compact(messages)
                if removed > 0:
                    self._compaction_count += 1
                    guard_event = {
                        "action": "threshold_checkpoint_compact",
                        "removed_msgs": removed,
                        "total_chars_before": total_chars,
                    }

        # policy == "append_only" 时绝不修改任何已有消息
        audit_info = self.tracker.inspect(messages)
        return audit_info, guard_event

    @staticmethod
    def _mutate_old_tools(
        messages: list[dict[str, Any]],
        max_total_chars: int = 12_000,
        keep_recent_tools: int = 3,
    ) -> int:
        """A2 原地折叠策略（对照组）：原地修改旧 role='tool' 内容，会破坏前缀缓存。"""
        total_chars = sum(len(str(m.get("content", ""))) for m in messages)
        if total_chars <= max_total_chars:
            return 0
        tool_indices = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
        old_indices = tool_indices[:-keep_recent_tools] if len(tool_indices) > keep_recent_tools else []
        compacted = 0
        for idx in old_indices:
            content = str(messages[idx].get("content", ""))
            if len(content) > 600 and "[历史工具输出已折叠" not in content:
                messages[idx]["content"] = (
                    content[:300]
                    + f"\n... [历史工具输出已折叠，原长 {len(content)} 字符] ..."
                )
                compacted += 1
        return compacted

    @staticmethod
    def _checkpoint_compact(messages: list[dict[str, Any]], keep_tail_msgs: int = 6) -> int:
        """高阈值一次性整段折叠：保留 messages[0:2]（System+User）与尾部最近现场，
        中间历史压缩成一条只读摘要（避免把单轮 tool_call/tool 对拆散）。
        """
        if len(messages) <= 2 + keep_tail_msgs:
            return 0

        # 找到一个安全的切分点：确保尾部第一条不是孤立的 role='tool'
        cut_idx = len(messages) - keep_tail_msgs
        while cut_idx > 2 and messages[cut_idx].get("role") == "tool":
            cut_idx -= 1
        if cut_idx <= 2:
            return 0

        middle = messages[2:cut_idx]
        # 提炼中间历史中调用过的工具与修改过的文件，生成轻量结构化 Checkpoint
        touched: list[str] = []
        for m in middle:
            if m.get("role") == "assistant" and m.get("tool_calls"):
                for tc in m["tool_calls"]:
                    fn = tc.get("function", {})
                    touched.append(f"{fn.get('name')}({str(fn.get('arguments', ''))[:80]})")

        summary_text = (
            "[Context Checkpoint Summary]\n"
            f"已将早期 {len(middle)} 条交互记录归档以释放上下文空间。历史操作摘要：\n"
            + "\n".join(f"- {item}" for item in touched[-12:])
        )
        checkpoint_msg = {"role": "user", "content": summary_text}
        messages[2:cut_idx] = [checkpoint_msg]
        return len(middle)
```

> **为什么 `mutate_threshold_chars` 默认设为 `12_000`？**  
> 在我们的 12 题基准里，中等偏长任务的总上下文通常在 15k～35k 字符之间。如果沿用 A2 的 `80_000` 阈值，12 题可能一次都不会触发折叠，你就看不到“原地折叠击穿缓存”的实验现象。设为 `12_000` 后，`a3_hugefile_log_01`、`a3_noisy_pytest_01`、`unsolvable_ext_01` 等题目都会稳定触发，让你用真金白银的 `cached_tokens` 曲线亲眼看到差别！

---

## 3. 将 `ContextManager` 接入 `agentic_loop.py`、`cli.py` 与 `dispatcher.py`

这一步改动非常干净，只需要改 3 处接线：

### 3.1 修改 `assignment3/src/agentic_loop.py`

1. 顶部导入 `ContextManager`：
   ```python
   from src.context_manager import ContextManager
   ```
2. 给 `run_agent_loop(...)` 增加参数 `context_policy: str = "append_only"`，并在循环开始前初始化：
   ```python
   ctx_mgr = ContextManager(policy=context_policy)
   ```
   同时把 `context_policy=context_policy` 也记入 `trace.log("run_start", ...)`，确保每份日志可追溯配置。
3. 在 `for step in range(1, max_steps + 1):` 开头，**替换**原来的 `compact_old_tool_outputs(messages)` 调用：
   ```python
   # 1. 上下文策略执行 + 前缀稳定性审计
   audit_info, guard_event = ctx_mgr.before_llm_call(messages)
   if guard_event is not None:
       print(f"[Context Guard] {guard_event}")
       trace.log("loop_guard", step=step, **guard_event)
   if audit_info["mutated"]:
       print(
           f"[Cache Audit] 警告：第 {step} 步检测到前缀被改写！"
           f"first_diff_idx={audit_info['first_diff_idx']} / prev_len={audit_info['prev_len']}"
       )
   trace.log("cache_audit", step=step, **audit_info)
   ```
4. 在 `execute_tool(...)` 拿到 `result` 之后、写入 `messages.append(...)` 之前，加入**入口瘦身**：
   ```python
   result = ctx_mgr.prepare_tool_output(tool_name, result)
   ```

### 3.2 修改 `assignment3/src/cli.py`

在 `argparse` 中新增 `--context-policy` 参数，并透传给 `run_agent_loop`：

```python
parser.add_argument(
    "--context-policy",
    choices=["mutate_old", "append_only", "threshold_compact"],
    default=os.getenv("CONTEXT_POLICY", "append_only"),
    help="上下文管理策略：mutate_old（A2原地折叠）/ append_only（缓存优先）/ threshold_compact（高阈值重置）",
)
```

调用 `run_agent_loop(...)` 时传入 `context_policy=args.context_policy`。

### 3.3 修改 `assignment3/eval/dispatcher.py`

在 `dispatcher.py` 的 `argparse` 中也新增 `--context-policy`（默认 `append_only`），并在构造 `cli_cmd` 时加上：

```python
"--context-policy", context_policy,
```

这样我们就能用一条命令一键切换三种策略做严格单变量消融实验！

---

## 4. 先跑离线单元测试（0 API 费用验证逻辑正确）

在花钱调 API 之前，先写一个 1 秒跑完的单元测试 `assignment3/tests/test_context_manager.py`，验证：
1. `append_only` 模式下连续 5 轮追加，`mutated` 永远为 `False`；
2. `mutate_old` 模式下超过阈值后，`PrefixStabilityTracker` 能精准报出 `mutated=True` 和 `first_diff_idx`；
3. `sanitize_tool_output` 能把 35 条 `[DEBUG]` 噪声折叠掉，同时完整保留末尾 `FAILED` 摘要。

创建 `assignment3/tests/test_context_manager.py`：

```python
"""离线单元测试：验证前缀稳定性审计与三种上下文策略行为。"""

from src.context_manager import ContextManager, sanitize_tool_output


def test_append_only_never_mutates_prefix():
    mgr = ContextManager(policy="append_only")
    msgs = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "fix bug"},
    ]
    a1, g1 = mgr.before_llm_call(msgs)
    assert not a1["mutated"] and g1 is None

    msgs.append({"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function", "function": {"name": "read_file", "arguments": "{}"}}]})
    msgs.append({"role": "tool", "tool_call_id": "1", "content": mgr.prepare_tool_output("read_file", "x" * 9000)})
    a2, g2 = mgr.before_llm_call(msgs)
    assert not a2["mutated"]
    assert a2["stable_prefix_msgs"] == 2
    assert g2 is None
    assert "Ingress Truncation" in msgs[-1]["content"]


def test_mutate_old_triggers_prefix_mutation_alarm():
    mgr = ContextManager(policy="mutate_old", mutate_threshold_chars=1500)
    msgs = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "fix bug"},
    ]
    mgr.before_llm_call(msgs)

    # 连续写入 4 条较长 tool 输出，超过 1500 字符阈值
    for i in range(4):
        msgs.append({"role": "assistant", "content": f"step {i}"})
        msgs.append({"role": "tool", "tool_call_id": str(i), "content": "A" * 800})
        audit, guard = mgr.before_llm_call(msgs)
        if i == 3:
            assert guard is not None and guard["action"] == "mutate_old_tools"
            assert audit["mutated"] is True
            assert audit["first_diff_idx"] == 3  # 第一条 tool 消息被原地改写！


def test_sanitize_filters_noisy_debug_lines_and_keeps_traceback():
    noisy = "\n".join([f"[DEBUG noisy trace {i}] checking..." for i in range(30)])
    noisy += "\nFAILED test_normalizer.py::test_normalize_slug - AssertionError"
    cleaned = sanitize_tool_output("run_bash", noisy, max_chars=2000)
    assert "已折叠 30 行 [DEBUG]" in cleaned
    assert "FAILED test_normalizer.py::test_normalize_slug" in cleaned
```

运行测试：

```bash
uv run pytest tests/test_context_manager.py -v
```

> **验收标准**：3 个用例全部 `PASSED`。

---

## 5. 跑严格三组消融实验 + 编写多版本对比脚本

现在，我们在相同的 12 题评测集、相同的模型和相同的 `max-steps=20` 下，**只改变 `--context-policy` 这一个变量**，跑出三组完整实验：

```bash
# 对照组 A：原地折叠旧输出（故意观测缓存击穿代价）
uv run python eval/dispatcher.py --exp v1a_mutate --context-policy mutate_old --workers 4
uv run python eval/profiler.py --exp v1a_mutate

# 实验组 B：入口瘦身 + 严格只追加（Prompt Caching 优先）
uv run python eval/dispatcher.py --exp v1b_append_only --context-policy append_only --workers 4
uv run python eval/profiler.py --exp v1b_append_only

# 实验组 C：高阈值整段 Checkpoint 重置
uv run python eval/dispatcher.py --exp v1c_threshold_compact --context-policy threshold_compact --workers 4
uv run python eval/profiler.py --exp v1c_threshold_compact
```

### 编写通用消融对比脚本 `eval/compare_ablation.py`

这个脚本不仅 Step 2 要用，后续 Step 3、Step 4、Step 5 每次加完优化项都可以直接用它一键生成论文/博客级 Markdown 对比表！新建 `assignment3/eval/compare_ablation.py`：

```python
"""汇总多个实验的 *_profile.json，打印消融对比表（可直接贴入 blog.md）。

用法示例:
  uv run python eval/compare_ablation.py v0_baseline v1a_mutate v1b_append_only v1c_threshold_compact
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def _load_profile(exp: str) -> dict:
    p = RESULTS_DIR / exp / f"{exp}_profile.json"
    if not p.exists():
        raise SystemExit(f"Error: 未找到体检报告 {p}，请先运行 profiler.py --exp {exp}")
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("用法: uv run python eval/compare_ablation.py <exp1> <exp2> ...")

    exps = sys.argv[1:]
    profiles = [_load_profile(e) for e in exps]
    base = profiles[0]
    base_cost = base.get("cost_per_solved_usd") or 1e-9

    print("\n| 实验版本 | Solved | Cache Hit % | Cache Drops | Total Tokens | Cost / Solved | 成本变化 | Time / Solved |")
    print("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for p in profiles:
        solved = f"{p['solved_tasks']}/{p['total_tasks']}"
        cache_pct = f"{p['cache_hit_rate'] * 100:.1f}%"
        drops = str(p.get("cache_drop_count", 0))
        tokens = f"{p['total_tokens']:,}"
        cps = p.get("cost_per_solved_usd")
        tps = p.get("time_per_solved_s")
        if cps is not None:
            delta_pct = (cps - base_cost) / base_cost * 100
            delta_str = "基准" if p["exp"] == base["exp"] else f"{delta_pct:+.1f}%"
            cps_str = f"${cps:.5f}"
        else:
            delta_str = "-"
            cps_str = "N/A"
        tps_str = f"{tps:.2f}s" if tps is not None else "N/A"
        print(f"| `{p['exp']}` | {solved} | {cache_pct} | {drops} | {tokens} | {cps_str} | {delta_str} | {tps_str} |")


if __name__ == "__main__":
    main()
```

运行对比：

```bash
uv run python eval/compare_ablation.py v0_baseline v1a_mutate v1b_append_only v1c_threshold_compact
```

### 如何深度解读你的实验数据？（直接沉淀为 `blog.md` 素材）

拿到对比表后，重点检查这 **3 个现象**：
1. **`v1a_mutate` vs `v1b_append_only`**：
   - 看看 `v1a_mutate` 的 `Cache Drops` 是不是明显增多、`Cache Hit %` 是不是显著下降？
   - 即使 `v1a_mutate` 的 `Total Tokens` 看起来略少，但因为大量原本该按低价（\$0.07/1M）计费的 Token 变成了全价（\$0.27/1M）的 Uncached Input，它的 **`Cost / Solved` 很可能反而比 `v1b_append_only` 更贵**！——如果复现出这个现象，请务必把具体某道题（例如 `a3_hugefile_log_01` 或 `unsolvable_ext_01`）的逐步 `prompt_tokens` / `cached_tokens` 截图留下来，这就是 CS2680 技术博客里最加分的“反直觉系统洞察”。
2. **`v0_baseline` vs `v1b_append_only`**：
   - 观察在 `a3_noisy_pytest_01` 和 `a3_hugefile_log_01` 上，入口瘦身（`Ingress Truncation`）削减了多少 Token，同时是否保持了 100% 不掉通过率。
3. **选出本阶段胜出配置**：
   - 正常情况下 `v1b_append_only`（或 `v1c_threshold_compact`）会在 **Pass Rate 不降、Cache Hit % 最高、Cost/Solved 最低** 上胜出，将其锁定为进入 Step 3 的新基线。

---

## 6. Step 2 验收自检清单（Checklist）

完成以下全部勾选后，即可进入 **A3 Step 3（工具层提效、只读工具并发执行与沙箱止损）**：

- [ ] 已完成代码审计：确认 System Prompt、Tool Schemas 不含任何动态时间戳/步数/易变字段
- [ ] 已实现 `src/context_manager.py`（包含 `PrefixStabilityTracker`、`sanitize_tool_output` 与 `ContextManager` 三种策略）
- [ ] 已将 `--context-policy` 接入 `src/agentic_loop.py`、`src/cli.py` 与 `eval/dispatcher.py`，日志中新增 `cache_audit` 事件
- [ ] 离线单元测试 `tests/test_context_manager.py` 全部通过
- [ ] 已在 12 题基准上完成 `v1a_mutate`、`v1b_append_only`、`v1c_threshold_compact` 三组单变量消融实验
- [ ] 已用 `eval/compare_ablation.py` 产出对比表，并用真实数据验证了“入口裁剪 + 只追加”相对“原地折叠”在 Prompt Cache 命中率与单题成本上的优势
