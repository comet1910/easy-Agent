# Stanford CS329Z 自学指南：Engineering AI Agents

> [!IMPORTANT]
> **一句话看懂这门课**：斯坦福 NLP Group 研究生课程（Diyi Yang / Michael Ryan / John Yang，Fall 2026）。核心只围绕 **三大支柱 —— System（系统架构）+ Data（数据飞轮）+ Evals（严谨评测）**，带你走完 **「无框架手写 Agent Harness → 框架与多智能体 → 优化与数据 → 工业级评测（Harbor/SWE-bench）→ 安全与前沿 Agent」** 全链路。

---

## 🎯 一、核心主线与立刻开学的入口

```mermaid
flowchart LR
    S1["1. 认知与底座\nL01-L02"] --> S2["2. 手写核心 Harness\nL03-L04 + HW1"]
    S2 --> S3["3. 框架 / 记忆 / 多智能体\nL05-L08"]
    S3 --> S4["4. 优化与数据飞轮\nL09, L11-L12"]
    S4 --> S5["5. 严谨评测体系\nL10, L13-L16 + HW2"]
    S5 --> S6["6. 安全与前沿交付\nL17-L19 + Project"]
```

### 课程定位一句话速查
- **和同仓库 `agent-scratch(cs2680)` 如何分工？**  
  **CS2680** 向下挖到底层 **LLM Serving 推理引擎**（vLLM / SGLang / PagedAttention）；**CS329Z** 向上做深 **Agent Engineering 全链路**（RAG / MCP / DSPy / Memory / Multi-Agent / GEPA / 数据飞轮 / Harbor 评测 / 隐私安全）。两门课正好上下互补。
- **考核重心（无笔试，全实战）**：**Course Project 40%**（其中 Results 评测占报告一半）｜ **Peer Review 20%** ｜ **HW1 + HW2 15%** ｜ **10 分钟闭卷口试 Quiz 15%** ｜ **Paper Video 10%**。

---

## 🧭 二、怎么学不走弯路（3 条铁律）

> [!TIP]
> **自学铁律 ①：先手写（HW1），再碰框架（L05）**  
> HW1 刻意禁用一切 Agent 框架，逼你只靠 chat-completion + Python 手写企业邮件检索（BM25）、工具调用、沙箱终端、持久记忆与人工确认（HITL）。亲手踩过坑再学 DSPy / LangGraph，才能看透框架隐藏的代价（Harness Tax）。

> [!TIP]
> **自学铁律 ②：Eval-First（评测前置）+ 成本帕累托**  
> 课程近一半内容都在讲 **Data + Evals**。切忌“跑通一个炫酷 Demo 就结束”——每次改动都必须用确定性单测 + 小评测集对比**准确率 vs. 成本/延迟**。

> [!WARNING]
> **自学铁律 ③：先跑免费 Mock 单测，再开小切片防烧钱**  
> 提前装好 [`uv`](https://docs.astral.sh/uv/) 与 Docker。L05 与 HW1 内置磁盘缓存（`.lm_cache/`），调试 HW1 时务必先跑 `uv run pytest`（零 API 费），再用 `CS329Z_EVAL_SLICE=5` + `CS329Z_BUDGET_USD` 预算熔断跑真实模型测试。

---

## 🗺️ 三、8 阶段自学总控表（建议 10～12 周）

先看清全局节奏，**当前学到哪一阶段，再展开下方对应阶段卡片查看详细步骤与论文直链**：

| 阶段 | 聚焦主题 | 对应讲次 & 核心作业 | 核心通关目标 | 建议周期 |
| :---: | :--- | :--- | :--- | :---: |
| **阶段 0** | 环境与先修 | Prerequisites | 装好 `uv` / Docker / API 缓存，补齐 NLP 基础 | `0.5 周` |
| **阶段 1** | 认知与 LLM 底座 | **L01 – L02** | 建立三层工程观，吃透 Attention / KV Cache / Context Engineering | `1 周` |
| **阶段 2** | 核心组件 + 手写 Harness | **L03 – L04 + HW1** | 掌握 RAG / BM25 / MCP，**无框架手写完整企业 AI 助手** | `2–3 周` |
| **阶段 3** | 框架、模式、记忆与多智能体 | **L05 – L08 + L05 Code** | 跑通 DSPy / LangGraph / Temporal，理清记忆分层与多智能体边界 | `2 周` |
| **阶段 4** | 优化与数据飞轮 | **L09、L11 – L12** | 实操 GEPA/MIPROv2 Prompt 进化，理解 GRPO 与合成数据飞轮 | `1–1.5 周` |
| **阶段 5** | 严谨评测与 Benchmark | **L10、L13 – L16 + HW2** | 掌握 4 元组框架与 LLM-as-Judge，用 Harbor 构建容器化评测任务 | `2 周` |
| **阶段 6** | 安全防线与前沿 Agent | **L17 – L19** | 提示注入/隐私红队攻防，拆解 Coding Agents 与 Proactive Agents | `1–1.5 周` |
| **阶段 7** | 综合大项目与论文精读 | **Project + Paper Study** | 交付 1 个带严格评测与可复现 README 的端到端 Agent 项目 | `2–3 周` |

---

## 📦 四、分阶段执行清单与资料库（按需展开）

<details>
<summary><b>阶段 0 · 先修准备与环境就绪（0.5～1 周，按需）</b></summary>

- **怎么学**：已有 LLM/Agent 开发经验直接配好 `uv`、Docker 和 `OPENROUTER_API_KEY` 即可跳过；基础薄弱可速览 CS224N Transformer / 微调章节。
- **官方先修参考**：[CS224N](https://web.stanford.edu/class/cs224n/) · [CS224U](https://web.stanford.edu/class/cs224u/) · [CS224V](https://web.stanford.edu/class/cs224v/) · [CS336](https://stanford-cs336.github.io/) · [uv 安装](https://docs.astral.sh/uv/getting-started/installation/)

</details>

<details open>
<summary><b>阶段 1 · 认知框架与 LLM 底座（L01–L02 · 强烈建议先精读详情页）</b></summary>

- **核心动作**：精读 [L01 详解页](L01/L01_STUDY_GUIDE.html) 与 [L02 详解页](L02/L02_STUDY_GUIDE.html)，完成各自的闭卷自测题与 Context Engineering 微实验，种下 2～3 个大项目选题种子。
- **核心资料**：
  - L01：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture01.pdf) · [Video](https://youtu.be/DGI4vucR71w) ｜ [Compound AI Systems](https://bair.berkeley.edu/blog/2024/02/18/compound-ai-systems/) · [Lilian Weng Agent 综述](https://lilianweng.github.io/posts/2023-06-23-agent/) · [AI Agents That Matter (Kapoor 2025)](https://arxiv.org/abs/2407.01502)
  - L02：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture02.pdf) · [Video](https://youtu.be/Vr1NzH8bT44) ｜ [Effective Context Engineering (Anthropic)](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) · [Linear Attention](https://arxiv.org/abs/2006.16236) · [Attention Is All You Need](https://arxiv.org/abs/1706.03762)
  - 拓展视频：Minxuan Cao — [Context Language Models](https://youtu.be/jtp9G5dfpXw)

- [ ] 通关 L01：完成 `cs329z/L01/L01_NOTES.md`（架构边界 + 6 道口试题 + 项目种子）
- [ ] 通关 L02：完成 `cs329z/L02/L02_NOTES.md`（KV Cache / 上下文微实验 + 故障诊断）

</details>

<details>
<summary><b>阶段 2 · 核心组件与无框架手写 Agent Harness（L03–L04 + HW1 · 最硬核阶段）</b></summary>

- **怎么学**：学完 [L03 详解页](L03/L03_STUDY_GUIDE.html) 和 L04 后，立刻 clone [HW1: assignment1-harness](https://github.com/cs329z/assignment1-harness)。按 **确定性单测（`uv run pytest`）→ 切片 Live 测试（`CS329Z_EVAL_SLICE=5`）→ 模拟用户评测（`cs329z_hw1.simulation`）** 逐题推进，完成后写一份 10 分钟口试版 Design Memo。
- **核心资料**：
  - L03：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture03.pdf) · [Video](https://youtu.be/psLc-46GqY0) ｜ [RAG (Lewis 2020)](https://arxiv.org/abs/2005.11401) · [DPR (2020)](https://arxiv.org/abs/2004.04906) · [ColBERT (2020)](https://arxiv.org/abs/2004.12832)
  - L04：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture04.pdf) · [Video](https://youtu.be/s0S38lz6O7M) ｜ [Toolformer](https://arxiv.org/abs/2302.04761) · [Gorilla](https://arxiv.org/abs/2305.15334) · [MCP Spec 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18)
  - 官方作业：[cs329z/assignment1-harness](https://github.com/cs329z/assignment1-harness)（含 `priority` / `digest` / `bm25` / `email_qa` / `search_docs` 与完整沙箱+记忆+HITL Agent）

- [ ] 通关 L03：手写 `mini_bm25_rrf.py` 并锁定 1 个大项目方向
- [ ] 通关 HW1：完成 Part 1 & Part 2 全部 `adapters.py` 并通过确定性与模拟用户评测
- [ ] 模拟 Quiz 1：写出 `notes/hw1_design_memo.md`（讲清检索、沙箱与上下文权衡）

</details>

<details>
<summary><b>阶段 3 · 框架抽象、设计模式、记忆与多智能体（L05–L08 + L05 Notebook）</b></summary>

- **怎么学**：先跑通 [lecture5-frameworks](https://github.com/cs329z/lecture5-frameworks) 的 `lecture5.ipynb` + `tinycal`（全流程仅约 1 美分），把 DSPy / LangGraph / Temporal 与你在 HW1 的手写代码做横向对比；带着批判性眼光读完记忆分层与多智能体失败论文，明确何时**不该**用多智能体。
- **核心资料**：
  - L05：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture05.pdf) · [Video](https://youtu.be/q0Q-Hy8TTps) · [Code](https://github.com/cs329z/lecture5-frameworks) ｜ [DSPy](https://arxiv.org/abs/2310.03714) · [LangGraph Docs](https://docs.langchain.com/oss/python/langgraph/overview) · [HarnessTax](https://arena.ai/blog/coding-agents-harness-tax)
  - L06：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture06.pdf) · [Video](https://youtu.be/JC_pLC5EX_w) ｜ [ReAct](https://arxiv.org/abs/2210.03629) · [Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents) · [Context Engineering](https://www.langchain.com/blog/context-engineering-for-agents) · [Reflexion](https://arxiv.org/abs/2303.11366) · [CodeAct](https://arxiv.org/abs/2402.01030)
  - L07：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture07.pdf) · [Video](https://youtu.be/qh5tP6PBZ6U) ｜ [CoALA](https://arxiv.org/abs/2309.02427) · [MemGPT](https://arxiv.org/abs/2310.08560) · [Generative Agents](https://arxiv.org/abs/2304.03442)
  - L08：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture08.pdf) · [Video](https://youtu.be/TlX_ft_PQIM) ｜ [AutoGen](https://arxiv.org/abs/2308.08155) · [Why Multi-Agent Systems Fail?](https://arxiv.org/abs/2503.13657) · [Science of Scaling Agents](https://arxiv.org/abs/2512.08296)
  - 拓展视频：[Harness²](https://www.youtube.com/watch?v=Xu4zoIHA1SA) · [From Recall to Forgetting](https://youtu.be/REns_mmifZE) · [MemAgent](https://drive.google.com/file/d/1ZkMwXkPBaDE0b5WbKzJFmaTEFIWVuTgL/view)

- [ ] 完整跑通 `lecture5-frameworks/lecture5.ipynb`（DSPy + LangGraph + Temporal）
- [ ] 整理 `notes/phase3_patterns_memory_mas.md`（单/多智能体选型清单）

</details>

<details>
<summary><b>阶段 4 · 系统优化与数据飞轮（L09、L11–L12）</b></summary>

- **怎么学**：把“优化”与“数据”合并学习。用 DSPy 的 **GEPA / MIPROv2** 对一个便宜小模型做一次自动 Prompt 进化实验，亲测成本与精度提升；严格建立 Train / Dev / Holdout 隔离规范。
- **核心资料**：
  - L09：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture09.pdf) · [Video](https://youtu.be/e_m99aR7_3Q) ｜ [GEPA (ICLR 2026)](https://arxiv.org/abs/2507.19457) · [MIPROv2](https://arxiv.org/abs/2406.11695) · [DeepSeekMath / GRPO](https://arxiv.org/abs/2402.03300)
  - L11：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture11.pdf) · [Video](https://youtu.be/HbgZFwWj4vY) ｜ [Data Flywheels (Shankar)](https://www.sh-reya.com/blog/ai-engineering-flywheel/) · [LLM Data Synthesis Survey](https://aclanthology.org/2024.emnlp-main.54/)
  - L12：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture12.pdf) · [Video](https://youtu.be/y2cwbmOy12U) ｜ [SWE-smith](https://arxiv.org/abs/2504.21798) · [Who Validates the Validators?](https://arxiv.org/abs/2404.12272) · [LIMA](https://arxiv.org/abs/2305.11206)
  - 拓展视频：[GEPA 解读](https://youtu.be/Zywt2oOPobk) · [Gödel Agent](https://www.youtube.com/watch?v=iBd7sPjKrcU)

- [ ] 跑通一次 DSPy GEPA / MIPROv2 自动优化对比实验
- [ ] 完成 `notes/phase4_opt_and_data.md`（Prompt vs. 权重优化决策表 + 项目数据飞轮方案）

</details>

<details>
<summary><b>阶段 5 · 严谨评测体系与 Benchmark 构造（L10、L13–L16 + HW2）</b></summary>

- **怎么学**：将 L10（Terminal-Bench）与 L13–L16 集中打通，clone [HW2: assignment2-harness](https://github.com/cs329z/assignment2-harness)，配好 Harbor + Docker（Apple Silicon 需 `export DOCKER_DEFAULT_PLATFORM=linux/amd64`），按 **4 元组框架（Request / Env / Stopping / Scorer）** 亲手打造防 Reward Hacking 的容器化评测任务与错误归因报告。
- **核心资料**：
  - L10 (Terminal-Bench)：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture10.pdf) · [Video](https://youtu.be/7GW-9ug2nvw) ｜ [tbench.ai](https://www.tbench.ai/) · [Terminal-Bench 论文](https://arxiv.org/abs/2601.11868)
  - L13 (Eval 基础)：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture13.pdf) · [Video](https://youtu.be/_iVIugwpiUI) ｜ [Agentic Benchmarks Best Practices](https://arxiv.org/abs/2507.02825) · [How to Build Good Benchmarks](https://ofir.io/How-to-Build-Good-Language-Modeling-Benchmarks/) · [tinyBenchmarks](https://arxiv.org/abs/2402.14992)
  - L14 (Andrew Ng 炉边谈话)：[Video](https://youtu.be/aDHf1r6ZZRA)
  - L15 (LLM-as-Judge)：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture15.pdf) · [Video](https://youtu.be/J61-q-mk9y0) ｜ [Demystifying Evals (Anthropic)](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) · [MT-Bench Judge](https://arxiv.org/abs/2306.05685) · [AutoMetrics](https://arxiv.org/abs/2512.17267) · [AutoLibra](https://openreview.net/forum?id=4BjGVZ7Bxn)
  - L16 (SWE-bench)：[Video](https://youtu.be/heiGKFgvJvk) ｜ [SWE-bench 论文](https://arxiv.org/abs/2310.06770)
  - 官方作业：[cs329z/assignment2-harness](https://github.com/cs329z/assignment2-harness) ｜ 拓展视频：[One-Sided Verification](https://youtu.be/ldKoEnAebRM) · [AgentClinic](https://youtu.be/wMKP5E1oKS8) · [INTIMA](https://www.youtube.com/watch?v=vRx2fj9CGTY)

- [ ] 完成 `assignment2-harness/` 全部 Harbor 评测任务并通过 `check_submission.py`
- [ ] 模拟 Quiz 2：沉淀 `notes/hw2_eval_checklist.md`（pass@k vs pass^k、Judge 偏差校准）

</details>

<details>
<summary><b>阶段 6 · 安全护栏与前沿 Agent 形态（L17–L19）</b></summary>

- **怎么学**：学完 L17 后直接对你自己在 HW1 写的邮件助手做 **红队攻击演练**（构造间接提示注入与隐私泄露样例）；结合 `claude-200line` 横向拆解 SWE-agent / OpenHands / Claude Code，再追踪 Proactive Agent（GUM / OpenClaw）。
- **核心资料**：
  - L17 (Safety)：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture17.pdf) · [Video](https://youtu.be/svGRZtwuUs4) ｜ [PrivacyLens](https://arxiv.org/abs/2409.00138) · [Privacy Risks via Simulation](https://arxiv.org/abs/2508.10880) · [Deanonymizers](https://arxiv.org/abs/2601.05918) · [Contextualized Privacy Defense](https://arxiv.org/abs/2603.02983) · [OpenAI Prompt Injections](https://openai.com/index/prompt-injections/)
  - L18 (Coding Agents)：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture18.pdf) · [Video](https://youtu.be/kx6314HoVPI) ｜ [SWE-agent](https://arxiv.org/abs/2405.15793) · [OpenHands](https://arxiv.org/abs/2407.16741) · [Claude Code Best Practices](https://www.anthropic.com/engineering/claude-code-best-practices) · [Long-Running Harnesses](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)
  - L19 (Proactive Agents)：[Slides](https://web.stanford.edu/class/cs329z/slides/lecture19.pdf) · [Video](https://youtu.be/qGPH0rxoBwE) ｜ [General User Models (GUM)](https://arxiv.org/abs/2505.10831) · [Next Action Predictors](https://arxiv.org/abs/2603.05923) · [OpenClaw](https://github.com/openclaw/openclaw)
  - 拓展视频：Defeating Prompt Injections by Design（[版本 1](https://youtu.be/Soe4YVhD6kg) · [版本 2](https://youtu.be/vjWIz2SQa8M)）

- [ ] 对自研 Agent 完成 3～5 个真实安全红队样例测试与加固（`notes/phase6_redteam.md`）
- [ ] 完成 Coding Agent 架构横向对比表（SWE-agent vs. OpenHands vs. Claude Code）

</details>

<details>
<summary><b>阶段 7 · 综合大项目（Course Project）与前沿论文精读</b></summary>

- **怎么学**：按斯坦福三里程碑推进——**阶段 2 末定 Proposal（数据先行）→ 阶段 4 末出 MVP 原型 → 阶段 6 后完成严格基线对比、Error Analysis 与一键复现 README**。牢记官方红线：**“A single working example is not an evaluation.”**
- **官方规范**：[Course Project 详细要求](https://cs329z.stanford.edu/project.html) · [ICLR 论文模板](https://www.overleaf.com/latex/templates/template-for-iclr-2025-conference-submission/gqzkdyycxtvt) · [Paper Video 评分标准](https://web.stanford.edu/class/cs329z/assignments/paper_video.pdf) · [学生优秀视频展映墙](https://cs329z.stanford.edu/paper-videos.html)

- [ ] 交付 `project/` 完整代码仓库（一键复现 README + 自动化评测脚本 + Error Analysis 报告）
- [ ] 交付 `paper_study/` 1 篇近一年前沿 Agent 论文的深度拆解提纲

</details>

---

## 📅 五、完整 19 讲课程大纲速查

| 讲次 | 模块 | 课程标题与一句话重点 | 官方直达 |
| :---: | :--- | :--- | :--- |
| **L01** | 基础与底座 | **Intro: What Are Agentic Systems?** — 五大组件、Workflow vs. Agent、三层工程观与五大挑战 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture01.pdf) · [Video](https://youtu.be/DGI4vucR71w) |
| **L02** | 基础与底座 | **LLMs for Builders** — 解码、Full/Linear Attention、RLVR、KV Cache 与 Context Engineering | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture02.pdf) · [Video](https://youtu.be/Vr1NzH8bT44) |
| **L03** | 核心组件 | **RAG + Agents** — 切块/Contextual/RAPTOR/HNSW、BM25/DPR/ColBERT、Agentic RAG 与 9 大失效 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture03.pdf) · [Video](https://youtu.be/psLc-46GqY0) |
| **L04** | 核心组件 | **Tool Use & Function Calling** — Toolformer、Gorilla、MCP 协议与工具评测基准（BFCL/τ-bench） | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture04.pdf) · [Video](https://youtu.be/s0S38lz6O7M) |
| **L05** | 框架与设计 | **Frameworks & Orchestration** — DSPy / LangGraph / Temporal 实操演示、开源 Harness 与 Harness Tax | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture05.pdf) · [Video](https://youtu.be/q0Q-Hy8TTps) · [Code](https://github.com/cs329z/lecture5-frameworks) |
| **L06** | 框架与设计 | **Agent Design Patterns & Scaffolds** — 5 种 Workflow、ReAct/Reflexion/CodeAct、上下文压缩与 Pi 案例 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture06.pdf) · [Video](https://youtu.be/JC_pLC5EX_w) |
| **L07** | 记忆与协作 | **Agent Memory Architectures** — 四类认知记忆、MemGPT 分层、技能库与遗忘/隐私难题 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture07.pdf) · [Video](https://youtu.be/qh5tP6PBZ6U) |
| **L08** | 记忆与协作 | **Multi-Agent Systems** — Orchestrator/Swarm/A2A、Worktree 隔离与多智能体失败归因 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture08.pdf) · [Video](https://youtu.be/TlX_ft_PQIM) |
| **L09** | 优化与数据 | **Optimization** — 上下文进化（MIPROv2/GEPA）vs. 权重优化（SFT/GRPO）与自进化优化器 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture09.pdf) · [Video](https://youtu.be/e_m99aR7_3Q) |
| **L10** | 评测体系 | **Guest: Terminal-Bench** — 真实终端容器环境下的高难 Agent 基准构建实战 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture10.pdf) · [Video](https://youtu.be/7GW-9ug2nvw) |
| **L11** | 优化与数据 | **What Data Do Agents Need?** — 轨迹/示范/反馈、优化 vs. 评测数据隔离与数据飞轮 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture11.pdf) · [Video](https://youtu.be/HbgZFwWj4vY) |
| **L12** | 优化与数据 | **Data Selection & Quality** — 高信息量筛选、小而精 Benchmark 与 SWE-smith 合成数据 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture12.pdf) · [Video](https://youtu.be/y2cwbmOy12U) |
| **L13** | 评测体系 | **Evaluation Fundamentals** — 4 元组评测框架（Request/Env/Stopping/Scorer）与好基准准则 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture13.pdf) · [Video](https://youtu.be/_iVIugwpiUI) |
| **L14** | 评测体系 | **Fireside Chat: Andrew Ng** — 吴恩达对谈 Agentic Workflows 产业落地与评估驱动迭代 | [Video](https://youtu.be/aDHf1r6ZZRA) |
| **L15** | 评测体系 | **LLM-as-Judge & Eval Infra** — 三类评分器、Judge 偏差校准、pass@k vs pass^k 与 AutoMetrics | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture15.pdf) · [Video](https://youtu.be/J61-q-mk9y0) |
| **L16** | 评测体系 | **Guest: SWE-bench** — Anthropic 团队分享 SWE-bench 演进与下一代编码能力评测 | [Video](https://youtu.be/heiGKFgvJvk) |
| **L17** | 安全与前沿 | **Agent Safety & Guardrails** — 隐私泄露、直接/间接提示注入、沙箱权限模型与 HITL 护栏 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture17.pdf) · [Video](https://youtu.be/svGRZtwuUs4) |
| **L18** | 安全与前沿 | **Coding & Software Agents** — SWE-agent / Claude Code / OpenHands 端到端架构与长程 Harness | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture18.pdf) · [Video](https://youtu.be/kx6314HoVPI) |
| **L19** | 安全与前沿 | **Proactive Agents** — 主动式个人智能体、General User Models（GUM）、OpenClaw 与混合主动权 | [Slides](https://web.stanford.edu/class/cs329z/slides/lecture19.pdf) · [Video](https://youtu.be/qGPH0rxoBwE) |

---

## 📁 六、推荐本地目录结构

```text
cs329z/
├── index.html                  # 本课程总览交互主页（双击浏览器打开）
├── CS329Z_STUDY_GUIDE.md       # 课程总览 Markdown 源文件
├── build_html.py               # 一键重新生成所有 HTML 页面
├── L01/ L02/ L03/ ...          # 分讲学习指南（.md + .html）与个人笔记
├── lecture5-frameworks/        # git clone https://github.com/cs329z/lecture5-frameworks
├── assignment1-harness/        # git clone https://github.com/cs329z/assignment1-harness
├── assignment2-harness/        # git clone https://github.com/cs329z/assignment2-harness
└── project/                    # 综合大项目（代码 + 评测 + 报告）
```
