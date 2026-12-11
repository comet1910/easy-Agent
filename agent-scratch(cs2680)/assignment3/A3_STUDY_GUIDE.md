# CS2680 Assignment 3 (`Mads-Opt`) 专项学习与实战指南

> 主题：**Mads-Opt: Make every token count（Harness Competition）**  
> 定位：CS2680 Part I 的收官大考（占课程总成绩 **20%**，定位等同于 Midterm）。在底层 LLM 保持为**黑盒 API**的前提下，系统性地优化围绕模型的一切 Harness 工程细节——**在不降低任务通过率（甚至提升解题数）的前提下，极致压低单题成本（Cost）与端到端延迟（Latency）**。

---

## 一、 A3 的目标是什么？

在 CS2680 的“Mads 五连栈”中：
- **A1 `Mads-Lens`**：学会**观测**工业级 Agent 的真实轨迹与成本结构；
- **A2 `Mads-Loop`**：从零**造出**一个能跑通真实任务的 Agent Harness 与可复现评测集；
- **A3 `Mads-Opt`**：进入真正的系统优化阶段——不再满足于“能跑通”，而是像系统工程师一样，通过 **Profiling → 提出假设 → 单变量消融实验（Ablation）→ 数据验证** 的严格闭环，把每个 Token 和每一秒延迟都花在刀刃上。

> **CS2680 核心工程观**：Agent 的成本与延迟绝不仅仅是模型单价决定的。多轮循环中不断膨胀的上下文、被意外击穿的 Prompt Cache、低效的串行工具调用、大材小用的模型选择以及不可解任务上的盲目空转，往往占据了 **60%～80% 的无效开销**。

完成 A3 后，你应该达到以下 **5 个核心目标**：

1. **建立 Token 经济学与 Profiling 能力**：能够把任意一条 Agent 轨迹拆解到 `System Prompt / Tool Schemas / History / Tool Outputs / Completion` 与 `Cache Read / Cache Write / Uncached Input`，精确定位“最贵、最慢的 20% 步骤”。
2. **吃透 Prompt Caching 与前缀稳定性权衡**：理解底层 KV-Cache 前缀复用对成本和 TTFT 的决定性作用；既会通过固定前缀最大化缓存命中率，也理解**“盲目做历史摘要/改写（Compaction）反而会击穿前缀缓存、导致总费用上升”**这一经典反直觉系统权衡。
3. **掌握上下文瘦身与并发执行技术**：通过精准工具设计、结构化输出裁剪、按需读取以及**并行工具调用（Parallel Tool Execution）**与任务级并发调度，同时压缩 Token 数与总步数（Turns），降低端到端墙钟时间（Wall-clock Latency）。
4. **掌握多模型路由（Model Routing）与控制流重构**：围绕 **Starter（便宜快模型）/ Standard（均衡模型）/ Expert（高能力旗舰模型）** 三档模型设计动态路由策略（探索用小模型、复杂推理/修复失败升级大模型），并引入针对不可解/卡死任务的**早停（Early Stopping）**机制与子代理上下文隔离（Subagent Isolation）。
5. **形成严谨的消融实验与技术写作闭环**：用多维 **Pareto 前沿（Pass Rate vs. Cost per Solved Task vs. Latency per Solved Task）** 量化每一项优化的真实收益，产出高质量的公开技术博客与演示视频。

---

## 二、 我需要完成什么？（任务、交付物与评分对齐）

### 1. 官方竞赛机制与评分标准（参考 CS2680 A3 规则）

| 维度 | 官方规范说明 | 自学落地方式 |
| :--- | :--- | :--- |
| **总分权重** | 占课程总成绩 **20%**（满分 100 分） | 作为 Part I 综合结业项目 |
| **系统性能（80 分）** | 在 26 道 SWE-bench Pro 任务上通过 Dispatcher 并发（最高 5 路）评测，按 **解题数（Tasks Solved）**、**单题成本（Cost/Solved）**、**单题耗时（Time/Solved）** 多维 Skyline 排名（基准线 16 题） | 基于 A2 的本地 Eval Set 扩充至 **12～20 道**分层任务（或接入公开 SWE-bench Lite / Verified 子集），用统一并发调度器跑出多维榜单 |
| **预算与超时约束** | 严格限制单次运行预算（如 \$10）、单日预算（如 \$30）及任务/全局超时 | 在本地 `run_all.sh` / Dispatcher 中硬编码 Token/费用预算上限与单题超时熔断 |
| **模型档位** | 提供 **Starter / Standard / Expert** 三档代理 API | 使用本地/商业 API 配置 2～3 档不同价位与能力的模型（如 Qwen/DeepSeek 轻量版 vs 旗舰版，或 Flash vs Pro） |
| **技术博客（10 分）** | 独立撰写的公开技术博客（官方严禁直接用 AI 代写），讲清优化思路、失败尝试与量化数据 | 撰写 `assignment3/blog.md`，图文并茂展示 Profiling、消融实验与 Pareto 曲线 |
| **演示视频（10 分）** | 配套架构与实战效果讲解视频 | 录制 5～10 分钟演示视频（展示 A1/A3 轨迹对比、优化前后跑分与核心代码走读） |

### 2. 核心优化模块清单

| 模块 | 需要实现的能力 |
| :--- | :--- |
| **Profiling 与诊断分析器** | 解析 `.jsonl` 轨迹日志，自动输出每道题及全量任务的：Token 构成占比、Prompt Cache 命中率、LLM 耗时 vs 工具耗时、步数分布、失败/超时归因。 |
| **Prompt Caching 稳定层** | 严格隔离静态前缀（System Prompt、Tool 定义、稳定仓库上下文）与动态信息；验证缓存命中率变化，避免因时间戳、随机排序或不当截断击穿前缀缓存。 |
| **上下文与工具优化层** | 减少冗余读取与无效步数（如批量读/搜工具、精准行号定位、编辑前上下文提示）；对历史长工具输出做缓存友好的裁剪或分级摘要；支持单轮多 `tool_calls` 并发执行。 |
| **多模型路由器（Model Router）** | 实现可配置路由策略（如按任务阶段路由、Cascade 级联升级、工具探索用 Starter / 补丁编写与报错排查切 Standard 或 Expert），记录每次路由决策原因与成本节省。 |
| **控制流与早停护栏** | 改进 A2 暴露的“不可解题黑洞”（如 A2 中 `unsolvable_ext_01` 独占 42% Token 与 109.9s）：加入工作区沙箱约束、死循环/无进展检测、环境缺失快速识别与预算感知早停。 |
| **并发评测调度器（Dispatcher）** | 支持多任务受控并发（如 `max_workers=4~5`）、配置文件驱动消融实验（`--profile baseline|opt_cache|opt_tools|opt_routing|full`），自动生成版本对比表与 Pareto 散点图。 |

### 3. 推荐目录结构与交付物（Deliverables）

```text
assignment3/
├── A3_STUDY_GUIDE.md          # 本学习指南
├── src/                       # 优化后的 Mads-Opt Agent Harness
│   ├── agentic_loop.py        # 核心循环（支持并发工具执行、早停、状态机控制流）
│   ├── router.py              # 多模型路由模块（Starter / Standard / Expert 策略）
│   ├── context_manager.py     # 前缀稳定性保障、缓存感知上下文裁剪/摘要
│   ├── tools.py               # 高效工具集（批量读取/搜索、精准编辑、安全沙箱）
│   ├── prompts.py             # 精简稳定的 System Prompt 与阶段化指令
│   └── logger.py              # 扩展版结构化追踪日志（记录路由决策、缓存读写、耗时拆解）
├── eval/
│   ├── dispatcher.py          # 并发任务调度与预算/超时控制
│   ├── profiler.py            # 轨迹 Profiling 脚本（Token 瀑布图、耗时分解、缓存率统计）
│   ├── ablation_runner.py     # 一键跑多组消融实验并汇总 Pareto 数据
│   ├── plot_pareto.py         # 生成 Pass Rate vs. Cost / Latency 帕累托前沿图
│   └── results/               # 各实验配置（v0_baseline → v5_full）的量化 JSON 与图表
├── logs/                      # 各版本运行的完整 .jsonl 轨迹（可导入 A1 Mads-Lens 对比）
├── configs/                   # 各消融实验配置文件（YAML/JSON）
└── blog.md                    # 公开技术博客（核心交付物：Profiling + 消融实验 + 深度复盘）
```

---

## 三、 如何学习与实操 A3？（5 步系统优化路线，建议周期 2～3 周）

> **衔接你的 A2 实测基线**：你在 `assignment2/writeup.md` 与 `eval/baseline_v1.json` 中已经拿到非常清晰的第一手线索：
> 1. 6 题中 `unsolvable_ext_01` 单题烧掉了 **67,974 tokens（占总消耗 42%）** 和 **109.9 秒**（其中 68 秒卡在无沙箱 `run_bash` 越界扫描与超时）；
> 2. `hard_newfile_01` 花了 10 步、27,830 tokens、17.68 秒；
> 3. 全量缓存命中率约 78%，但随着任务变长、步数增多，上下文增长与缓存失效率会迅速放大。  
> **A3 的所有优化都应从这类真实 Profiling 证据出发，绝不凭感觉瞎改。**

---

### Step 1：升级评测集 + 搭建 Profiling 工具链（第 1～3 天）

**第一原则：没有 Profiling 就没有优化。**

1. **扩充 A3 压测评测集（建议 12～20 题）**：
   - 在 A2 现有的 6 题基础上，增加更能暴露系统瓶颈的任务类型：
     - **大仓库/多文件跨模块修复**（考验搜索效率与上下文膨胀控制）；
     - **复杂逻辑/多轮测试调试题**（考验模型路由与控制流）；
     - **高噪声输出题**（如大量 pytest 日志，考验输出裁剪）；
     - **2～3 道明确不可解/缺依赖题**（考验早停与沙箱止损能力）。
   - 或者直接拉取公开的 **SWE-bench Lite / Verified** 10～20 道 Python 任务（配合 Docker）作为评测基准。
2. **编写 `eval/profiler.py`**：
   - 扫描 A2 Baseline 跑出的所有 `.jsonl` 日志，输出一份**基线瓶颈体检报告**：
     - **Token 瀑布拆解**：System Prompt + Tool Schema 占多少？历史消息占多少？Tool Outputs 占多少？Output Completion 占多少？
     - **Cache 效率分析**：每一步的 `cached_tokens / prompt_tokens` 曲线，检查哪一步发生了缓存击穿（命中率骤降）。
     - **时间分解**：总耗时中 `LLM TTFT + Decode` 占多少？`Tool Execution` 占多少？是否出现长尾超时？
     - **浪费统计**：空转步数、重复工具调用、编辑失败重试、不可解题消耗占比。
3. **锁定 `v0_baseline` 成绩单**：把扩容后评测集上的 A2 原始版本成绩固化为后续所有消融实验的对照基准。

---

### Step 2：前缀稳定性与 Prompt Caching 极致优化（第 4～6 天）

这是黑盒 API 优化中**性价比最高、副作用最小**的一步，但极易踩坑。

1. **审计所有破坏前缀缓存的隐形杀手**：
   - 检查 System Prompt 与 Tool Definitions：是否存在动态时间戳、随机任务 ID、每次排序不一致的字典 Key、或在中途动态增删工具定义？——**全部剥离或移到消息末尾**。
   - 保持静态前缀严格按 `System Prompt → Tool Schemas → 固定任务说明` 顺序排列。
2. **审慎评估上下文压缩（Compaction）与缓存击穿的权衡**：
   - 在 A2 中你实现了 `compact_old_tool_outputs`（就地修改早期消息中的长工具输出）。**在 A3 中必须做对照实验验证**：
     - 修改历史消息会导致**该位置之后的全部 Prompt Prefix 缓存失效**，下一轮必须重新按全价（Cache Write / Uncached）计费！
     - 对比三种策略在真实长轨迹上的总费用与延迟：
       - **策略 A（纯追加 + 入口截断）**：工具结果在**写入历史前**就做好精准截断，写入后绝不修改历史消息，最大化前缀缓存命中率；
       - **策略 B（按阈值整段摘要 Compaction）**：仅当上下文真正逼近阈值（如 60%～70% 窗口）时，才触发一次结构化摘要重置前缀，而不是每步都改写历史；
       - **策略 C（A2 旧版逐轮折叠）**：作为对照，用数据看它到底省钱了还是更贵了。
3. **跑消融实验 `v1_cache`**：验证缓存命中率、Uncached Input Tokens、Cost 与 TTFT 的真实变化。

---

### Step 3：工具层提效与并发执行（第 7～10 天）

减少“来回对话的轮数（Turns）”往往比单轮省几百 Token 收益大得多，因为**每多 1 轮 LLM 调用，整个历史前缀就要再付一次费，并叠加一次完整的网络 + 推理延迟**。

1. **工具合并与信息密度提升**：
   - 提供支持批量操作的只读工具（例如一次读取多个文件片段、一次执行多关键字搜索，或启动时附带精简的仓库目录树 `repo_map`），把原本 3～4 轮的“列目录 → 搜文件 → 读文件”压缩为 1 轮。
   - 优化 `run_bash` 与测试输出：自动过滤冗长的进度条/警告噪声，只保留失败用例摘要与核心 Traceback。
   - 优化编辑工具反馈：减少 `edit_file` 匹配失败造成的返工步数。
2. **并行工具调用与执行（Parallel Tool Calling & Execution）**：
   - 在 System Prompt 中显式鼓励模型在探索阶段**单轮并发发出多个互不依赖的只读工具调用**（如同时 `read_file` 源码与测试文件）。
   - 在 Harness 执行层使用 `ThreadPoolExecutor` / `asyncio.gather` **并发执行**同一轮返回的所有只读 `tool_calls`（写操作/Shell 变更按安全顺序串行），并将结果按 `tool_call_id` 顺序回填。
3. **沙箱与超时止损**：
   - 将工具执行严格限制在任务工作区（Docker 容器或路径白名单校验），彻底杜绝类似 A2 中 Agent 扫描 `~/.cache` 导致 60s 超时的情况。
4. **跑消融实验 `v2_tools_parallel`**：观察平均步数（Avg Steps）、Tool 耗时与总延迟的下降幅度。

---

### Step 4：多模型路由（Model Routing）与控制流重构（第 11～15 天）

这是 A3 最具含金量、也最能拉开排行榜差距的阶段。

1. **设计三档模型路由（Starter / Standard / Expert）**：
   - **按阶段路由（Phase-based Routing）**：
     - *探索与定位阶段*（读目录、grep、收集上下文）或 *简单摘要/格式化* → 使用便宜快速的 **Starter** 模型；
     - *常规代码修改与测试验证* → 使用性价比高的 **Standard** 模型；
     - *复杂架构修改、连续 2 次测试失败后的根因分析* → 动态升级到 **Expert** 模型。
   - **级联路由（Cascade / Escalation）**：
     - 先用便宜模型尝试低成本求解与跑测；若验证未通过或模型置信度低/陷入报错循环，再携带精炼后的失败摘要升级到强模型接管。
   - **注意跨模型缓存影响**：频繁在两个模型之间来回切换，会导致各自服务端的 Prompt Cache 无法复用！设计路由时尽量保持**阶段连续性**（例如前 3 步统一 Starter，确定修改方案后切 Standard/Expert 一鼓作气完成，或通过 Subagent 隔离探索上下文）。
2. **控制流重构与 Subagent 隔离**：
   - **Explore Subagent（上下文隔离）**：把耗费大量 Token 的代码库搜索交给独立短生命周期的子代理（用便宜模型），只把精炼后的“相关文件 + 行号 + 结论”返回主代理，防止主上下文被大量探索噪声污染。
   - **早停与预算感知（Early Stopping & Budget-Aware Control）**：
     - 当检测到环境硬缺失（如私有包不存在、网络不可达、连续多轮无有效进展）时，主动终止并输出明确诊断，不再烧光 `max_steps`；
     - 接近步数/预算上限时注入收敛提示，督促模型尽快收尾提交验证。
3. **跑消融实验 `v3_routing` & `v4_control_flow`**：重点观察 **Cost per Solved Task** 与 **Pass Rate** 之间的权衡。

---

### Step 5：严格消融实验、绘制 Pareto 前沿与撰写技术博客（第 16～20 天）

1. **汇总完整消融实验表（示例格式）**：

| 实验版本 | 核心改动 | Pass Rate | Avg Steps | Avg Tokens | Cache Hit % | Cost / Solved | Latency / Solved |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `v0_baseline` | A2 原始 Harness | — | — | — | — | — | — |
| `v1_cache` | + 前缀稳定 & 缓存友好裁剪 | — | — | — | — | — | — |
| `v2_tools` | + 批量工具 & 并发执行 & 沙箱 | — | — | — | — | — | — |
| `v3_routing` | + Starter/Standard/Expert 路由 | — | — | — | — | — | — |
| `v4_full` | + 早停 & Subagent 上下文隔离 | — | — | — | — | — | — |

2. **绘制两张核心 Pareto 前沿图（`eval/plot_pareto.py`）**：
   - **图 1**：`Cost per Solved Task (X轴)` vs. `Tasks Solved / Pass Rate (Y轴)`；
   - **图 2**：`Latency per Solved Task (X轴)` vs. `Tasks Solved / Pass Rate (Y轴)`。
3. **撰写公开技术博客 `assignment3/blog.md`**（模拟 CS2680 10 分评分标准）：
   - **不要只写“我做了什么”**，要讲清楚完整的系统工程故事：
     1. **问题诊断**：用 A2 Baseline 的 Profiling 数据展示钱和时间到底花在了哪里；
     2. **核心优化与权衡**：逐项展示你的优化设计，**特别要诚实记录“直觉上有效但实测翻车/退化”的负向实验**（例如某次 Compaction 击穿缓存导致费用反升、或路由切换过于频繁导致准确率骤降）；
     3. **消融数据与 Pareto 曲线**：用严格对照数据证明最终方案的综合收益；
     4. **可迁移的系统洞察**：总结黑盒 API 侧优化的天花板在哪里——自然引出 **A4 `Mads-Serve`**（为什么必须掌控底层推理引擎）。
4. **录制演示视频（可选但强烈建议完成）**：
   - 5～10 分钟，展示 A1 `Mads-Lens` 中同一道题优化前后的轨迹对比、并发评测实时跑分以及核心路由/缓存代码讲解。

---

## 四、 验收自检清单（Checklist）

- [ ] 拥有至少 12～20 道覆盖多种难度的自动化评测任务，支持受控并发调度与严格 `git apply` 验分
- [ ] 完成 `eval/profiler.py`，能对任意运行日志输出 Token 构成、Cache 命中率、LLM/Tool 耗时分解与浪费统计
- [ ] 修复前缀缓存污染问题，并用数据验证了“入口截断 vs 历史改写/摘要”对 Prompt Cache 命中率与总成本的影响
- [ ] 实现只读工具并发执行与高效批量检索/读取，显著降低平均步数与端到端延迟
- [ ] 实现至少 2～3 档模型的动态路由策略（`router.py`），在保持/提升 Pass Rate 的同时显著降低单题成本
- [ ] 实现针对不可解任务与无进展循环的早停与沙箱止损机制，消除长尾 Token/时间黑洞
- [ ] 完成至少 4～5 组严格单变量消融实验，产出完整数据表与 `Accuracy vs. Cost / Latency` Pareto 前沿图
- [ ] 完成独立撰写的深度技术博客 `assignment3/blog.md`（包含正向收益与负向踩坑复盘）及配套演示视频

---

## 五、 在线参考资料与必读论文

### 课程官方资源
- **CS2680 官方主页**：[cs2680.seas.harvard.edu](https://cs2680.seas.harvard.edu/) / [cs2680.com](https://cs2680.com)
- **CS2680 官方阅读清单（Context Management / Cost-Effective Optimization / Routing）**：[Readings by Date](https://cs2680.seas.harvard.edu/readings/)
- **Harvard MaDSys Lab GitHub**：[github.com/HarvardMadSys](https://github.com/HarvardMadSys)

### 模型路由与成本优化核心论文
- **级联路由经典**：[FrugalGPT: How to Use Large Language Models While Reducing Cost and Improving Performance (arXiv:2305.05176)](https://arxiv.org/abs/2305.05176)
- **动态路由学习**：[RouteLLM: Learning to Route LLMs with Preference Data (arXiv:2406.18665)](https://arxiv.org/abs/2406.18665)
- **自验证级联升级**：[AutoMix: Automatically Mixing Language Models (arXiv:2310.12963)](https://arxiv.org/abs/2310.12963)

### 上下文工程与 Prompt Caching 工程实践
- **Agent 架构与上下文工程指南**：[Anthropic Research: Building Effective Agents](https://www.anthropic.com/research/building-effective-agents)
- **上下文工程深度解析**：[Anthropic Engineering: Effective Context Engineering for AI Agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- **Prompt Caching 官方文档**：参考 OpenAI / Anthropic / DeepSeek / Qwen API 文档中的 **Prompt Caching** 与 **Parallel Tool Calling** 最佳实践章节
