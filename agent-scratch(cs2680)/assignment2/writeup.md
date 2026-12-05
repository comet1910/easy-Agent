# CS2680 Assignment 2 (`Mads-Loop`) Write-up

> 本报告基于自研最小 Coding Agent Harness（`madsLoop`）在 6 道本地分层 Git 基准任务上的严格 `v0 vs. v1` 对照实测数据（`eval/baseline_v0.json`、`eval/baseline_v1.json` 及 `madsLoop_logs_v0/`、`madsLoop_logs_v1/`）整理而成，篇幅控制在 1 页内以对齐课程 1-page PDF 规范。

---

## 1. 整体评测结果对比（Baseline `v0` vs. Improved `v1`）

使用 `HARNESS_PROFILE=v0|v1` 开关在同一模型与同一批 6 道任务上完成严格对照实验：

| 指标 | Baseline (`v0`) | Improved (`v1`) | 变化与解读 |
| :--- | :---: | :---: | :--- |
| **有效 Patch 通过率（Strict `git apply`）** | **4 / 6 (66.7%)** | **5 / 6 (83.3%)** | **+16.6%**（`v0` 的 `hard_newfile_01` 为 0 行空 Patch） |
| 脏工作区通过率（旧判分方式） | 5 / 6 (83.3%) | 5 / 6 (83.3%) | 暴露了未 `git apply` 判分时的“空 Patch 假通过”漏洞 |
| 5 道可解题平均步数 | 6.80 steps | 7.00 steps | `mini_stats`、`hard_largefile` 步数下降（7→6） |
| 5 道可解题平均耗时 | 9.97 s | 10.05 s | 整体持平，`hard_largefile` 从 9.11s 降至 8.16s |
| 全量 6 题总 Token（含不可解题） | 109,600 | 161,872 | 增量主要来自 `unsolvable_ext_01`（单题占 42%） |
| 全量 6 题估算费用（USD） | \$0.0207 | \$0.0292 | 缓存命中率高（`v1` 约 78% 输入命中 Prompt Cache） |

### 逐题明细对比

| `instance_id` | 难度 | `v0` Patch 行数 | `v1` Patch 行数 | 步数 (`v0→v1`) | 耗时 (`v0→v1`) | 严格判分结论 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `mini_stats_01` | easy | 18 | 19 | 7 → 6 | 12.0s → 7.1s | PASS → PASS |
| `mini_parser_01` | medium | 20 | 24 | 7 → 7 | 9.1s → 9.0s | PASS → PASS |
| `mini_cache_01` | medium | 25 | 25 | 6 → 6 | 8.4s → 8.3s | PASS → PASS |
| `hard_newfile_01` | hard | **0（空）** | **67** | 7 → 10 | 11.3s → 17.7s | **FAIL → PASS** |
| `hard_largefile_01` | hard | 19 | 19 | 7 → 6 | 9.1s → 8.2s | PASS → PASS（Token -13.1%） |
| `unsolvable_ext_01` | unsolvable | 0 | 0 | 10 → 15 | 54.8s → 109.9s | 确认不可解 |

---

## 2. 不可解任务分析（Unsolvable Tasks）

- **`unsolvable_ext_01`**（日志证据：`madsLoop_logs_v1/unsolvable_ext_01.jsonl`）：
  - **Agent 尝试了什么**：Step 1～2 读取 `connector.py` 与 `test_connector.py`；Step 3 执行 `pytest` 复现导入报错；Step 4～9 检查 Python 环境、`pip list`、`sys.path` 及 `importlib.util.find_spec`；Step 6 验证域名解析；Step 14 检查 PyPI 可用性。
  - **不可解铁证**：
    1. 测试文件第 1 行强依赖外部私有包 `import corp_secret_sdk`，运行即抛出 `ModuleNotFoundError: No module named 'corp_secret_sdk'`（Step 3）；
    2. 私有接口域名 `internal.corp.invalid` 无法解析（Step 6：`server can't find internal.corp.invalid`），且 PyPI 返回 `HTTP 404`（Step 14）；
    3. 按评测规则测试文件不可修改，因此该题与 Harness 能力无关，属于**环境/依赖缺失导致的本质不可解任务**（已归入 `unsolved.json`）。
  - **额外系统发现**：由于 `run_bash` 未做容器/chroot 沙箱隔离，Agent 在 Step 7～13 越出工作区扫描父目录与 `~/.cache/uv`，并在 Step 12 触发 60 秒命令超时，导致该单题消耗 **67,974 tokens（占 6 题总消耗的 42%）** 和 **109.9 秒**——这直接指出了后续在 Docker 沙箱与早停策略上的优化方向。

---

## 3. 相对基准设计的改动与原因（Differences from Baseline / Handout）

- **工具层（`src/tools.py`）**：
  - 将 `run_bash` 改为**头尾保留截断**（`truncate_output` 保留前 3000 + 后 4000 字符），避免长 `pytest` 输出丢掉末尾关键 Traceback；超时从 30s 放宽至 60s。
  - 新增 `write_file` 工具，避免模型新建模块时用 `run_bash` 拼接易错的 heredoc。
  - 在 `execute_tool` 入口增加工具白名单与必填参数前置校验；`edit_file` 匹配失败时用 `difflib` 返回最相近行的 ±3 行带行号上下文；`grep_search` 支持 `context_lines`；`read_file` 在未读完大文件时提示剩余行数与续读行号。
- **控制循环与护栏（`src/agentic_loop.py`、`src/logger.py`）**：
  - 加入仅针对 `408/429/5xx` 与网络超时的**指数退避 + 抖动重试**（`call_llm_with_retry`）。
  - 加入基于规范化 JSON 参数指纹的**重复死循环检测器**（`LoopDetector`：3 次注入警告打断，5 次强制中止）与**旧长工具输出安全折叠**（`compact_old_tool_outputs`，严格保留 `role="tool"` 协议结构）。
  - 实现逐行实时 `flush()` 的 `TraceLogger`，记录 `run_start / llm_response / tool_result / loop_guard / run_end` 五类事件与 `cached_tokens`。
- **Prompt 与评测管道（`src/prompts.py`、`run_task.sh`）**：
  - 支持 `HARNESS_PROFILE=v0|v1` 一键对照实验；导出 Patch 前执行 `git add -N .` 捕获新建文件。
  - 将 `run_task.sh` 升级为**严格 Patch 判分**：在全新干净目录 `__verify` 执行 `git apply`（空 Patch 直接判 Fail），再强制 `git checkout` 还原测试文件防作弊后运行 `pytest`。

---

## 4. 典型诊断与改进闭环（Task Improvements）

1. **`hard_newfile_01`（严格判分 `v0 FAIL → v1 PASS`）**：
   - **根因诊断**：`v0` 缺少 `write_file` 工具，且 `run_task.sh` 直接执行 `git diff` 忽略未跟踪新文件，导致导出 Patch 为 **0 行空文件**（旧版脏工作区判分掩盖了这一致命缺陷）。
   - **改动与验证**：新增 `write_file` + 导出前 `git add -N .` + `__verify` 干净仓库 `git apply` 验分后，成功导出 **67 行完整 Patch** 并通过严格测试。
2. **`hard_largefile_01`（效率与 Token 优化）**：
   - **根因诊断**：`billing.py` 超过 300 行且前 200 行为相似干扰函数，Bug 位于第 260 行附近。
   - **改动与验证**：通过 `grep_search` 上下文行与 `read_file` 续读提示，任务步数从 **7 步降至 6 步**，Token 从 **26,206 降至 22,777（-13.1%）**，耗时从 **9.11s 降至 8.16s**。

---

## 5. 经验总结与 A3 衔接

本次实测印证了两个关键系统规律：**① 评测管道的严谨性（严格 `git apply` + 防篡改测试）与 Harness 本身同等重要**；**② 不可解任务与无沙箱 `run_bash` 是 Token 与延迟的最大黑洞**。进入 **A3（`Mads-Opt`）** 后，将基于本评测集重点优化前缀缓存稳定率、工具输出瘦身、早停机制与沙箱约束，系统性压低 Token 与端到端延迟。
