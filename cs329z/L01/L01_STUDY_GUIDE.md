# 🚀 CS329Z · L01 学习指南：Introduction — What Are Agentic Systems?

| 维度 | 详情 |
| :--- | :--- |
| **所属模块** | Theme 1 · Foundations & Landscape（Week 1） |
| **官方视频** | [▶ YouTube · Lecture 01](https://youtu.be/DGI4vucR71w) |
| **官方讲义** | [📄 lecture01.pdf（71 页）](https://web.stanford.edu/class/cs329z/slides/lecture01.pdf) |
| **建议耗时** | **3 ～ 5 小时**（视频讲义 `1.5h` + 必读文献 `1.5–2h` + 代码映射与闭卷输出 `1h`） |
| **核心产出** | 本目录下新建 `L01_NOTES.md`（6 道闭卷口试题 + 4 场景选型表 + 2～3 个项目种子） |

> [!IMPORTANT]
> **官方学习目标（Slide 17）**：*Get familiar with an agent loop on top of LLMs, key components of agents, and open problems about agent training and eval.*  
> **一句话抓住 L01 的核心**：建立 **「System + Data + Evals」** 三层工程观，看懂 Agent 的五大组件与控制流边界，并在写第一行代码前先避开“只刷准确率、忽视成本与安全”的常见陷阱。

---

## 🎯 一、学完本讲必须达到的 4 个目标

| 编号 | 能力维度 | 可检验的通关标准 | 对应讲义 |
| :---: | :--- | :--- | :---: |
| **G1** | **架构边界判别** | 能用一句话区分 **单一模型 / Workflow / Autonomous Agent**，并准确判断给定任务该选哪一种 | Slides 55–56 |
| **G2** | **五大组件拆解** | 能徒手画出 Agent 的 **5 大核心组件**，并映射到 `Thought → Act → Obs` 循环与真实代码行 | Slides 29–53 |
| **G3** | **三层工程思维** | 明白 Agent 工程 = **System + Data + Evals**，能从 **Cost-Accuracy 帕累托前沿** 评判方案好坏 | Slide 55 & Kapoor'25 |
| **G4** | **风险与痛点直觉** | 讲得清 **可靠性、训练、长程、安全、评测** 五大挑战，理解为何「任务完成 ≠ 行为安全」 | Slides 61–70 |

---

## 🧠 二、核心知识精粹（71 页 Slides 高亮提炼）

> [!WARNING]
> **开课第一警示 · 别让 AI 废掉你的调试能力（Slides 14–16）**  
> 课堂引用 **Shen & Tamkin (Anthropic, 2026)** 随机对照实验（52 名工程师学习新 Python 库）：直接依赖 AI 写代码的组在后续测验中**低了 17%（约两个绩点档次）**，差距最大的正是资深工程师最核心的 **Debugging 能力**。  
> 👉 **铁律：*Use AI to learn how to learn***——用 AI 提问、讨论、Review，但每个设计权衡都必须能**脱稿讲明白**。

### 1. Agent 架构解剖：五大组件与循环映射（Slides 29–53）

```mermaid
flowchart LR
    Env["Environment (外部世界)\nOS / 终端 / 浏览器 / 数据库"] -->|"Obs: 观察结果"| Core
    Core["LLM Core (推理引擎)\n+ Planning & Reasoning\nThink[...] 内部状态更新"] -->|"Write / Read"| Mem["Memory (记忆层)\nEpisodic / Semantic / Procedural"]
    Mem -->|"Traces & Skills"| Core
    Core -->|"Act: 工具调用"| Tools["Tools (工具层)\nSelect -> Args -> Validate -> Execute"]
    Tools -->|"沙箱执行动作"| Env
```

| 组件 | ReAct 映射 | 核心机制与课堂关键词 |
| :--- | :---: | :--- |
| **LLM Core** | `the model` | 基础决策引擎，负责语言理解、推理与动作生成 |
| **Planning & Reasoning** | `Think[...]` | **更新自身状态的内部动作**；带来**泛化（Generalization）**与**对齐（Alignment）**。<br>• 纯 CoT 易幻觉（如 *Apple Remote → Front Row* 案例），**ReAct** 边查边想抑制幻觉<br>• 进阶推理范式：**Self-Consistency**（多路径投票）、**Reflexion**（自然语言反思经验）、**Multi-Agent Debate**、**Orchestrator（Magentic-One）** |
| **Memory** | `traces so far` | 上下文窗口装不下所有历史，且长文难聚焦。按内容分三类长期记忆：<br>• **Episodic（情景）**：追加事件流 + 启发式检索（*Generative Agents*）<br>• **Semantic（语义）**：LLM 从事件提炼出的知识/事实<br>• **Procedural（程序）**：可复用的代码技能库 + Embedding 检索（*Voyager*） |
| **Tools** | `Act:` | 一次工具调用的 **4 步解剖**：**`Select`**（选工具）→ **`Arguments`**（填参）→ **`Validate`**（Schema/约束解码校验）→ **`Execute`**（沙箱执行回传）；演进：**Toolformer → Gorilla → MCP** |
| **Environment** | `Obs:` | Agent 感知并施加影响的外部世界（桌面 OS、Shell、Web、数据库、App） |

---

### 2. 核心分水岭：Workflow vs. Agent 与工程三层模型（Slides 55–59）

> [!IMPORTANT]
> **Workflow 和 Agent 都属于 Compound AI Systems（复合 AI 系统）！**  
> 它们唯一的本质区别是——**由谁决定下一步执行什么？**

| 对比维度 | ⚙️ Workflow（工作流） | 🤖 Autonomous Agent（自主智能体） |
| :--- | :--- | :--- |
| **控制流归属** | **代码写死步骤**（确定性编排） | **LLM 动态决定下一步**（循环自主决策） |
| **典型案例** | `Agentless`、`AlphaCode 2`（采样百万方案再过滤打分） | `SWE-agent`、`Claude Code` |
| **优势** | 成本可控、延迟稳定、易测试、错误不发散 | 灵活度极高、能处理开放式/多步探索任务 |
| **代价** | 面对未知分支和模糊需求时扩展受限 | **错误逐步累积**、上下文漂移、成本与风险难控 |

* **CS329Z 全课三层工程模型（Slide 55）**：无论架构多复杂，Agent 工程只做三件事——**① The System（架构与编排）**、**② The Data（示范/轨迹/上下文）**、**③ The Evals（评测集 + 指标）**。

---

### 3. 构建 Agent 的五大核心挑战（Slides 61–70）

| 挑战 | 核心症结 | 课堂点名指标 / 震撼案例 | 后续深挖 |
| :--- | :--- | :--- | :---: |
| **1. Reliability 可靠性** | 多步串联下错误指数级放大 | 衡量三维度：**Consistency**（多次运行一致性）、**Robustness**（微扰稳健性）、**Predictable Failure Modes**（可恢复失败）；警惕 **Capability-Reliability Gap**（HAL 看板） | L06 / L15 |
| **2. Training 训练难** | 奖励稀疏、长程信用分配难 | Rollout 轨迹采样极其昂贵 | L09 / L11 |
| **3. Long-horizon 长程** | 上下文持续膨胀与目标漂移 | 信息过载、Context Rot、中途忘初心 | L02 / L06 / L07 |
| **4. Safety 安全防线** | **Task Completion ≠ Safety Compliance** | • 视觉弹窗对抗攻击成功率高达 **87%**（Zhang et al. 2024）<br>• **PrivacyLens**：隐私规范泄露风险<br>• **HarnessAudit Bench**、**Reward Tampering（奉承/篡改奖励）**、**Multi-agent Collusion（METR 2026）** | L17 |
| **5. Evaluation 评测难** | 只追单维准确率导致过度设计 | **Kapoor et al. (2025)**：简单重试/路由基线常以 **1/50 成本**打平复杂 SOTA Agent 框架 → 必须看 **Cost-Accuracy 帕累托前沿** | L10 / L13–16 |

<details>
<summary><b>📜 展开速览：Agent 演进简史（Slides 18–27）</b></summary>

1. **符号与分布式起源（1973–1986）**：Hewitt 等人提出 **Actor Formalism**（1973）→ Contract Net Protocol（1980）→ Minsky《Society of Mind》（1986）。
2. **经典智能体定义（1990s）**：Wooldridge & Jennings（1995）定义 Agent 四特性（**自主性、协作性、反应性、主动性**）；Russell & Norvig（1995）定义“传感器感知 + 执行器行动”。
3. **强化学习时代（1998–2015）**：Sutton & Barto Agent-Environment Loop → DQN（2015）。
4. **LLM 时代爆发（2020–至今）**：GPT-3 ICL → MRKL（2022）→ **ReAct（2022.10）** → ChatGPT（2022.11）→ GPT-4 & BabyAGI / AutoGPT（2023.03）→ 模型能力跃迁为 Agentic Capability。

</details>

---

## 🗺️ 三、L01 怎么学：4 步高效行动路线

### Step 1 · 带着 5 个锚点问题看课（⏱️ 90 min）
同步打开 [YouTube 视频](https://youtu.be/DGI4vucR71w) 与 [lecture01.pdf](https://web.stanford.edu/class/cs329z/slides/lecture01.pdf)，**边看边在脑中找答案**：
1. 为什么 `AlphaCode 2` 算 **Workflow**，而 `SWE-agent` 算 **Agent**？
2. 若单步准确率 `90%`、连续走 `10` 步且无纠错，端到端成功率只剩多少？（`0.9¹⁰ ≈ 34.9%`）
3. `ReAct` 是如何具体解决纯 `CoT` 幻觉问题的？
4. `Episodic / Semantic / Procedural` 三类记忆的 **Write** 和 **Read** 分别怎么实现？
5. 为什么“模型能力变强”并不自动带来“生产级 Agent 可靠”？

### Step 2 · 按优先级精读 3 篇官方必读文献（⏱️ 90～120 min）

> [!TIP]
> **阅读顺序建议：先短博客搭框架，再啃核心方法论论文**，不要上来就从头逐字精读长论文。

| 顺序 | 必读文献 | 预计耗时 | 必抓核心要点（带着目标读） |
| :---: | :--- | :---: | :--- |
| **①** | [The Shift from Models to Compound AI Systems](https://bair.berkeley.edu/blog/2024/02/18/compound-ai-systems/) *(Zaharia et al., BAIR 2024)* | `20 min` | 为何单靠堆大模型不够？复合系统的 4 大新工程难题（设计空间、联合优化、延迟成本、链路调试） |
| **②** | [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/) *(Lilian Weng, 2023)* | `30 min` | 速览 **Planning / Memory / Tool Use** 经典图谱，与课堂 5 组件互相印证 |
| **③** | [AI Agents That Matter](https://arxiv.org/abs/2407.01502) *(Kapoor et al., TMLR 2025)* | `50 min` | **本讲最核心论文！** 精读对「唯准确率论」的批判、**Cost-Accuracy Pareto 前沿**实验、Holdout 集缺失与基准过拟合分析 |

### Step 3 · 代码落位：把概念映射到真实仓库（⏱️ 30 min）
打开你当前仓库中已有的极简 Agent（如 `claude-200line/` 或 `agent-scratch(cs2680)/assignment2/`）：
- 逐行标注哪几行对应 **LLM Core / Reasoning / Memory / Tools（4 步）/ Environment**。
- 实跑一个任务，观察一次真实的轨迹日志，找找是否已经出现上下文膨胀、工具参数报错或结果波动。

### Step 4 · 闭卷复盘与输出（⏱️ 30 min）
在 `cs329z/L01/` 下创建 `L01_NOTES.md`，完成下方所有 **必做交付物**，确认验收打勾后再进入 L02。

---

## ✅ 四、你需要完成什么（Deliverables & 实操模板）

> 所有产出统一写入 **`cs329z/L01/L01_NOTES.md`**。

### 📌 必做 1：6 道闭卷自测题（模拟斯坦福 10 分钟口试）
合上 Slides，用自己的语言简明作答（每题 3～5 句话）：
1. **概念辨析**：一句话讲清 Compound AI System、Workflow、Autonomous Agent 的包含与区别，各举 1 例。
2. **边界划分**：拆解一个最小 Coding Agent 的 5 个组件时，**Memory** 和 **Environment** 的职责边界在哪里？
3. **工具解剖**：Tool Call 的 4 个步骤分别是什么？哪一步最适合做**约束解码**？哪一步必须做**沙箱隔离**？
4. **帕累托权衡**：若某多步反思 Agent 准确率比简单重试高 2%，但 API 成本贵 20 倍，按《AI Agents That Matter》你会如何评判？
5. **可靠性三维度**：各举一个反例，说明 Consistency、Robustness、Predictable Failure Modes 分别测什么。
6. **安全盲区**：为什么评测集 100% 通过的 Agent 上线后仍可能出大事故？写出至少 2 种 L01 提到的安全失效场景。

---

### 📌 必做 2：Workflow vs. Agent 架构选型练习
将下表复制到 `L01_NOTES.md` 中，填写你的选型（`单次 LLM / 纯代码`、`固定 Workflow`、`自主 Agent`）及 2 句理由：

| 业务场景 | 你的选型 | 核心理由（不确定性 / 容错成本 / 性价比） |
| :--- | :---: | :--- |
| **A.** 每天定时将 50 封客户邮件按 5 个固定类别打标并入库 | *待填* | *待填* |
| **B.** 给大型开源仓库提 PR，修复一个描述模糊、需跨多文件定位与反复跑单测的 Bug | *待填* | *待填* |
| **C.** 将 PDF 财报按固定模板抽 12 个财务字段，并用 Python 校验勾稽关系 | *待填* | *待填* |
| **D.** 自主调研“2026 主流开源向量数据库选型”，查资料对比并输出技术报告 | *待填* | *待填* |

---

### 📌 必做 3：种下 Course Project 选题种子（2～3 个想法）
提前用 **System / Data / Evals** 三层框架写 2～3 个你真正想做的 Agent 选题（复制到 `L01_NOTES.md`）：

```markdown
### 项目想法 #1：<一句话名称>
- **Problem**：解决什么真实痛点？为什么不能用普通脚本或固定 Workflow 搞定？
- **System**：核心需要哪些工具（Tools）、运行环境（Env）和记忆（Memory）？
- **Data**：测试任务与输入数据从哪里获取？（拒绝“手动编 2 个例子”）
- **Evals**：如何自动化/客观衡量成败？（代码校验 / LLM Judge / 成本与耗时指标）
```

---

### ⭐ 选做加分项（强烈推荐）
- **代码解剖**：在 `L01_NOTES.md` 中把本仓库 `claude-200line/` 的核心代码映射到 L01 的 5 大组件。
- **数据直觉**：打开 [Princeton HAL Reliability Dashboard](https://hal.cs.princeton.edu/reliability/)，看一眼前沿模型在“能力 vs. 可靠性”与“成本 vs. 准确率”上的真实散点图。

---

### 🏁 L01 通关验收 Checklist

- [ ] **看课**：看完 Lecture 01 视频并通读 71 页 `lecture01.pdf`
- [ ] **精读**：读完 3 篇官方必读文献（BAIR 复合系统 / Lilian Weng 综述 / Kapoor *AI Agents That Matter*）
- [ ] **输出**：完成 `cs329z/L01/L01_NOTES.md`（6 道闭卷题 + 4 场景选型表 + 2～3 个项目种子）
- [ ] **环境**：确认本地 `uv` 已安装可用，为后续 L05 与 HW1 铺平道路

---

## 📚 五、本阶段延伸资料速查

<details>
<summary><b>🔗 展开查看：课堂 Slides 点名提及的全部高价值延伸链接</b></summary>

- **AI 辅助学习实验**：Shen & Tamkin (Anthropic, 2026). [AI Assistance and Coding Skills](https://www.anthropic.com/research/AI-assistance-coding-skills)
- **可靠性与成本看板**：[Princeton HAL Leaderboard & Reliability Dashboard](https://hal.cs.princeton.edu/reliability/)
- **安全与对齐基准**：
  - [HarnessAudit Bench（任务完成 vs. 安全合规）](https://harnessaudit.github.io/)
  - [Anthropic Research: Reward Tampering](https://www.anthropic.com/research/reward-tampering)
  - Zhang, Yu & Yang (2024). [Attacking Vision-Language Computer Agents via Pop-ups](https://arxiv.org/abs/2411.02391)
  - Shao et al. (2024). [PrivacyLens: Evaluating Privacy Norm Awareness of LMs in Action](https://arxiv.org/abs/2409.00138)
  - METR (2026). [Multi-agent Collusion Incident Investigation](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/#core-takeaways-about-this-incident)
- **拓展学生 Paper Video**：Minxuan Cao — [Context Language Models](https://youtu.be/jtp9G5dfpXw)

</details>

---

> **⏭️ 下一站 · L02（LLMs for Builders）**：完成上方 Checklist 后，进入 L02 深入解码策略、长上下文退化、约束解码与 Context Engineering。
