# A2 Step 4 详细实操指南：日志归因诊断、Harness 迭代与 Write-up 撰写

> 目标：从“把 Agent 跑通”进阶到 **“用量化数据与日志证据驱动系统迭代”**——系统分析 Baseline 失败案例，区分 **Harness 缺陷** 与 **任务本身不可解**，针对性改进 Harness 将至少 **2 道失败题变为通过**，并产出 `solved_after_change.json`、`unsolved.json` 与 `writeup.md`（可导出 1 页 `writeup.pdf`）。

```text
  Baseline v0 (baseline_v0.json + madsLoop_logs_v0/)
                         │
                         ▼
               1. eval/diagnose.py 逐题拆解失败轨迹
                         │
          ┌──────────────┴──────────────┐
          ▼                             ▼
   任务本身不可解                  Harness 缺陷
  (环境缺失/需求矛盾)       (工具/Prompt/循环/截断缺陷)
          │                             │
          ▼                             ▼
    unsolved.json            2. 针对性改造 src/ 代码
   (附日志铁证)              3. 重跑 ./run_all.sh -> v1
                                        │
                                        ▼
                            4. 对比 v0 vs v1 指标
                                        │
                                        ▼
                            solved_after_change.json
                                        │
                                        ▼
                            5. 撰写 writeup.md / .pdf
```

下面按 **6 个小步**手把手完成 A2 的收官阶段。

---

## 1. 先检查 Baseline v0：如果全绿，补充 3 道“压力题”暴露短板

先回顾你 Step 3 跑出的 `eval/baseline_v0.json`：
- 如果已经有不少失败任务（例如 ≥ 3 道失败），直接进入第 2 步开始诊断。
- 如果前 3 道基础题（`mini_stats_01`、`mini_parser_01`、`mini_cache_01`）在 v0 就**全部通过了**，说明题目还没压出 Harness 的真实短板！

建议在 `eval/setup_eval_repos.py` 中补充 **3 道专门暴露常见 Harness 缺陷与不可解场景的题目**，再重跑一次基准作为真正的 `v0`：

| `instance_id` | 类型 | 专门暴露的问题 |
| :--- | :---: | :--- |
| `hard_newfile_01` | Harness 缺陷 | 题目要求**新建一个模块文件**（如 `validators.py`）并被测试导入。当前 Harness 既没有 `write_file` 工具，且 `run_task.sh` 的 `git diff` 默认不包含未跟踪的新文件，v0 极易失败或 Patch 为空！ |
| `hard_largefile_01` | Harness 缺陷 | 目标文件超过 300 行且包含多处相似代码块（Bug 在第 260 行附近）。默认 `read_file` 只读 1～200 行，且 `edit_file` 匹配失败时缺少上下文提示，容易导致模型改错或反复 `edit_file` 报错。 |
| `unsolvable_ext_01` | 任务不可解 | 测试强依赖一个本地不存在的私有包（如 `import corp_secret_sdk`）或要求连接离线环境无法访问的内部接口，无论 Harness 怎么改都无法通过，用于演练“用日志证明任务不可解”。 |

补充完题目后，**务必用初始 `v0` 配置在同一批 6 道题上跑出严格对齐的 Baseline**，并备份成绩单与原始日志（切忌拿“3 题 v0”对比“6 题 v1”）：

```bash
cd assignment2
uv run python eval/setup_eval_repos.py
HARNESS_PROFILE=v0 ./run_all.sh

# 备份 v0 成绩单与原始日志，作为后续严格 A/B 对比的基准
cp eval/baseline_summary.json eval/baseline_v0.json
rm -rf madsLoop_logs_v0 && cp -r madsLoop_logs madsLoop_logs_v0
```

---

## 2. 编写日志诊断脚本（`eval/diagnose.py`）

不要靠肉眼一行行翻几百行原始 `.jsonl`！写一个轻量诊断脚本 `eval/diagnose.py`，一键把所有失败任务的“案发现场”浓缩成可读报告：

```python
"""读取 baseline_summary.json、results/*.json 与 madsLoop_logs/*.jsonl，打印失败任务诊断报告。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT_DIR / "eval"
LOGS_DIR = ROOT_DIR / "madsLoop_logs"


def inspect_task(instance_id: str, log_dir: Path = LOGS_DIR) -> None:
    """打印单个任务的完整决策轨迹摘要、工具报错与验收测试输出。"""
    result_path = EVAL_DIR / "results" / f"{instance_id}.json"
    log_path = log_dir / f"{instance_id}.jsonl"

    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    print("=" * 72)
    print(f"任务: {instance_id} | passed={result.get('passed')} | patch_lines={result.get('patch_lines', 0)}")
    print("=" * 72)

    if not log_path.exists():
        print("  (未找到日志文件)")
        return

    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        evt = json.loads(line)
        etype = evt.get("event_type")
        step = evt.get("step", "-")
        if etype == "tool_result":
            flag = "ERROR" if evt.get("is_error") else "OK   "
            out_preview = str(evt.get("output", "")).replace("\n", " ")[:140]
            print(f"  [Step {step:>2}] Tool {evt['tool_name']:11s} | {flag} | {evt.get('duration_ms', 0):6.1f}ms | {out_preview}")
        elif etype == "loop_guard":
            print(f"  [Step {step:>2}] *** LOOP GUARD: {evt.get('action')} ***")
        elif etype == "run_end":
            print(
                f"  [End] status={evt.get('status')} | steps={evt.get('steps')} | "
                f"tokens={evt.get('total_prompt_tokens', 0) + evt.get('total_completion_tokens', 0)}"
            )

    if not result.get("passed"):
        print("\n--- 验收测试输出（末尾） ---")
        print(result.get("test_output", "(无输出)")[-800:])
    print()


def main() -> None:
    # 可传具体 instance_id 查看单题，不传则自动诊断所有失败任务
    if len(sys.argv) > 1:
        for iid in sys.argv[1:]:
            inspect_task(iid)
        return

    summary = json.loads((EVAL_DIR / "baseline_summary.json").read_text(encoding="utf-8"))
    failed = [t["instance_id"] for t in summary["tasks"] if not t["passed"]]
    if not failed:
        print("所有任务均已通过！可传入具体 instance_id 查看成功轨迹。")
        return
    print(f"共发现 {len(failed)} 个失败任务：{failed}\n")
    for iid in failed:
        inspect_task(iid)


if __name__ == "__main__":
    main()
```

运行诊断：

```bash
uv run python eval/diagnose.py
```

---

## 3. 用“四维归因矩阵”给每个失败任务定性

对着 `eval/diagnose.py` 的输出，把每个失败任务归入以下 4 类之一，并记下关键日志行号/步骤作为证据：

| 归因类别 | 典型日志特征 | 归属结论 |
| :--- | :--- | :--- |
| **1. 工具 / 管道缺陷** | 频繁出现 `Error: 未找到 old_str`；模型试图用 `run_bash("cat <<EOF > ...")` 迂回建文件；Patch 行数为 0（新文件没被 `git diff` 捕获） | **改 Harness（`tools.py` / `run_task.sh`）** |
| **2. Prompt / 工作流缺陷** | 改完代码没跑 `pytest` 就直接结束；或者看到测试失败没读堆栈就瞎改其他文件 | **改 Harness（`prompts.py`）** |
| **3. 上下文 / 循环缺陷** | 触发 `max_steps_reached` 或 `loop_detected`；反复翻页读同一个大文件浪费大量步数 | **改 Harness（`agentic_loop.py` / 工具返回格式）** |
| **4. 任务本身不可解** | Agent 准确找到问题并尝试排查，但日志明确显示缺失外部私有依赖、测试本身有不可修复错误或需求自相矛盾 | **归入 `unsolved.json`（保留日志证据）** |

---

## 4. 小步快跑实施 Harness 针对性迭代（v0 → v1）

**工程铁律：控制变量——必须在完全相同的任务集、同一模型下，通过 `HARNESS_PROFILE=v0|v1`（或 `--profile`）开关严格对比改前改后的效果。**

下面列出 CS2680 A2 中最常见、收益最高的 **5 项 Harness 与评测管道改进**（根据你自己的诊断结果按需实施）：

### 改进 A：新增 `write_file` 工具 + 导出 Patch 前跟踪新文件
- **解决痛点**：需要新建文件时，模型只能用 `run_bash` 拼 `cat << 'EOF'`，极易出现引号转义错误；且 `git diff` 默认忽略 untracked 新文件导致 Patch 为空（`patch_lines=0`）。
- **改法**：
  1. 在 `src/tools.py` 的 `TOOL_SCHEMAS`、`REQUIRED_ARGS`、`execute_tool` 中新增 `write_file(path, content)`（内部先走 `_safe_path` 校验，再 `target.parent.mkdir(parents=True, exist_ok=True)` 并写入内容）。
  2. 在 `run_task.sh` 导出 Patch 前，先清理缓存再执行 `git add -N .`（`--intent-to-add`，让新建文件也被 `git diff` 完整记录进 `.patch`）。

### 改进 B：升级 `edit_file` 匹配失败时的“相近行提示”
- **解决痛点**：`edit_file` 返回 `未找到 old_str` 后，模型常常盲猜空格再重试 2～3 次。
- **改法**：在 `src/tools.py` 的 `edit_file` 报错分支中，取 `old_str` 的第一行非空文本，用 `difflib.get_close_matches` 定位文件中最接近的行号，把附近 ±3 行带行号内容附在错误信息里，让模型下一轮一次改准。

### 改进 C：让 `grep_search` 支持上下文行（`-C`）+ `read_file` 续读提示
- **解决痛点**：单行匹配经常看不清函数签名和缩进，迫使模型多花一轮 `read_file`；大文件读完前 200 行后容易遗漏后半段。
- **改法**：在 `grep_search` 中增加可选参数 `context_lines: int = 0`（对应 `grep -C`），并在 `read_file` 的输出末尾当 `end < total` 时显式提示 `... (文件共 {total} 行，剩余 {total - end} 行，可指定 start_line={end + 1} 继续读取)`。

### 改进 D：基于失败日志迭代 `src/prompts.py`
- 根据你实际观察到的坏习惯补充精准约束，例如：
  - 禁止未运行测试就结束任务；
  - 新建模块优先使用 `write_file`；
  - 当 `edit_file` 报错时，必须核对准确原文后再改，禁止连续盲试；
  - 若确认问题源于外部私有依赖缺失，**禁止盲目用 `pip/uv install` 联网安装不存在的包或大范围扫盘超时**，明确报告阻塞证据并立即止损。

### 改进 E：升级 `run_task.sh` 为严格 Patch 判分（杜绝“空 Patch 假通过”）
- **解决痛点**：如果直接在 Agent 修改过的工作区跑 `pytest`，即使 `git diff` 导出的是 0 行空 Patch（例如未跟踪的新建文件），测试也可能在脏工作区“假通过”。
- **改法**：对齐 SWE-bench / CS2680 判分机制，在 `run_task.sh` 第 5 步新建临时干净目录 `eval/workspaces/<id>__verify`，执行 `git apply "$PATCH_FILE"`（若 Patch 为空或 apply 失败直接判 `FAIL`），再强制 `git checkout` 还原测试文件并运行 `pytest`，最后清理 `__verify` 目录。

### 使用 `HARNESS_PROFILE` 跑严格对照实验并量化对比

在 `src/prompts.py`、`src/tools.py`、`src/agentic_loop.py`、`src/cli.py` 与 `run_task.sh` 中接入 `HARNESS_PROFILE=v0|v1` 开关后，按以下 3 步完成严格 A/B 实验：

```bash
cd assignment2

# 1. 跑真正的 v0（旧版 Harness）
HARNESS_PROFILE=v0 ./run_all.sh
cp eval/baseline_summary.json eval/baseline_v0.json
rm -rf madsLoop_logs_v0 && cp -r madsLoop_logs madsLoop_logs_v0

# 2. 跑真正的 v1（增强版 Harness）
HARNESS_PROFILE=v1 ./run_all.sh
cp eval/baseline_summary.json eval/baseline_v1.json
rm -rf madsLoop_logs_v1 && cp -r madsLoop_logs madsLoop_logs_v1

# 3. 运行对比脚本查看 Pass Rate / Steps / Patch Lines / Latency / Tokens 差异
uv run python eval/compare_versions.py
```

> **实验复盘提醒**：使用强商业模型跑轻量级仓库时，前几道基础题在 `v0` 上也可能通过；此时不要只看 `Pass Rate`，务必重点对比 **`patch_lines`（是否空 Patch）**、**单题耗时与 `tool_s`（是否触发 `run_bash` 越界扫盘或 60s 超时）**、**`steps`** 与 **`total_tokens`**。

---

## 5. 生成交付数据集：`solved_after_change.json` 与 `unsolved.json`

对照 CS2680 A2 的提交要求，在 `assignment2/` 根目录整理两个 JSON 文件：

### 5.1 `assignment2/solved_after_change.json`（至少 2 道 `v0 失败 → v1 通过` 的任务）

```json
[
  {
    "instance_id": "hard_newfile_01",
    "v0_passed": false,
    "v1_passed": true,
    "v0_failure_reason": "缺少 write_file 工具且 git diff 未包含未跟踪的新文件，导致导出 Patch 为空。",
    "harness_change": "在 src/tools.py 新增 write_file 工具，并在 run_task.sh 导出 diff 前增加 git add -N .。",
    "v0_log": "madsLoop_logs_v0/hard_newfile_01.jsonl",
    "v1_log": "madsLoop_logs_v1/hard_newfile_01.jsonl"
  },
  {
    "instance_id": "hard_largefile_01",
    "v0_passed": false,
    "v1_passed": true,
    "v0_failure_reason": "文件超过 200 行，edit_file 多次因缩进不匹配失败并耗尽步数。",
    "harness_change": "read_file 增加剩余行提示，edit_file 未匹配时返回最相近行的带行号上下文。",
    "v0_log": "madsLoop_logs_v0/hard_largefile_01.jsonl",
    "v1_log": "madsLoop_logs_v1/hard_largefile_01.jsonl"
  }
]
```

### 5.2 `assignment2/unsolved.json`（不可解或仍未解决的任务及证据）

```json
[
  {
    "instance_id": "unsolvable_ext_01",
    "category": "inherently_unsolvable",
    "evidence": "在 Step 1 运行 pytest 时直接抛出 ModuleNotFoundError: No module named 'corp_secret_sdk'；Agent 在 Step 2-3 检查了仓库目录与配置，确认该私有包未随仓库提供且无法通过修改仓库代码解决。",
    "log_file": "madsLoop_logs_v1/unsolvable_ext_01.jsonl"
  }
]
```

---

## 6. 撰写 `assignment2/writeup.md`（并可选导出 1 页 `writeup.pdf`）

CS2680 官方要求 Write-up 严格控制在 **1 页 PDF** 内——这意味着**不要写流水账，每一句话都要有数据或日志支撑**。

直接按下面模板在 `assignment2/writeup.md` 中填写你的实测数据：

```markdown
# CS2680 Assignment 2 (`Mads-Loop`) Write-up

## 1. 整体评测结果对比（Baseline v0 vs. Improved v1）

| 指标 | Baseline (v0) | Improved (v1) | 变化 |
| :--- | :---: | :---: | :---: |
| Pass Rate | X / N (xx%) | Y / N (yy%) | +zz% |
| Avg Steps | ... | ... | ... |
| Total Tokens | ... | ... | ... |
| Total Tool Errors | ... | ... | ... |
| Est. Cost (USD) | $... | $... | ... |

## 2. 不可解任务分析（Unsolvable Tasks）
- **`<instance_id>`**：
  - **Agent 尝试了什么**：Step 1 运行测试触发 `...`，Step 2～3 检查了 `...`。
  - **不可解证据**：日志 `madsLoop_logs_v1/<id>.jsonl` 第 X 步显示 `...`，证明问题源于任务环境/需求本身，与 Harness 实现无关。

## 3. 相对基准设计的改动与原因（Differences from Baseline / Handout）
- **工具层（`src/tools.py`）**：
  - 将 `run_bash` 改为头尾保留截断（保留末尾 Traceback），避免长测试日志丢掉关键报错。
  - 新增 `write_file` 与必填参数前置校验，升级 `edit_file` 匹配失败时的相近行上下文提示。
- **控制循环与护栏（`src/agentic_loop.py`）**：
  - 加入 429/5xx 指数退避重试、`LoopDetector` 死循环打断/中止、以及旧长工具输出安全折叠。
- **Prompt 与评测管道（`src/prompts.py` / `run_task.sh`）**：
  - 强制“先复现、再修改、后回归”及遇到外部私有依赖缺失时禁止盲目 `pip/uv install` 止损。
  - 升级为严格 Patch 判分：导出前 `git add -N .` 捕获新文件，在全新干净目录 `git apply` 后强制还原测试文件再跑 `pytest`，彻底杜绝“空 Patch 假通过”。

## 4. 从失败到通过的典型诊断闭环（Task Improvements）
1. **`<task_1>`（v0 Fail → v1 Pass）**：
   - **根因诊断**：v0 日志显示 ...
   - **改动与效果**：实施上述改动 X 后，步数从 A 降至 B，测试全绿。
2. **`<task_2>`（v0 Fail → v1 Pass）**：
   - **根因诊断**：v0 日志显示 ...
   - **改动与效果**：实施上述改动 Y 后，工具报错从 M 降至 N，测试全绿。
```

> **导出 1 页 PDF 小技巧**：写完 `writeup.md` 后，用 VS Code 的 Markdown Preview / Typora / 浏览器打开打印为 PDF，缩放比例调至 `85%～95%` 即可干净压进 1 页。

---

## 7. A2 全阶段最终验收总清单（Final Checklist）

- [ ] `src/` 下核心模块齐全（`prompts.py`、`tools.py`、`logger.py`、`agentic_loop.py`、`cli.py`）且单元测试全绿
- [ ] `run_task.sh` 与 `run_all.sh` 可一键复现全量评测，输出标准 `patches.json` 与 `madsLoop_logs/*.jsonl`
- [ ] 完整保留了改动前后的两份基线数据（`eval/baseline_v0.json` 与 `eval/baseline_v1.json`）及日志
- [ ] 完成 `solved_after_change.json`（至少 2 道从失败变通过的任务 + 根因与改动说明）
- [ ] 完成 `unsolved.json`（不可解任务的 `instance_id` + 运行日志铁证）
- [ ] 完成 `assignment2/writeup.md`（并可选导出 1 页 `writeup.pdf`），清晰回答官方 3 个核心问题

> **下一阶段预告（A3 `Mads-Opt`）**：你现在已经拥有了自研的 `madsLoop`、可复现的 Eval Set、结构化日志与 Baseline 成绩单——接下来在 A3 中，你可以严格控制变量，围绕 **Prompt Caching 前缀稳定性、工具输出瘦身、历史轨迹压缩（Compaction）、大小模型路由与并行工具调用**，在你的 Eval Set 上画出 **Accuracy vs. Cost / Latency** 的 Pareto 前沿曲线！
