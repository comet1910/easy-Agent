# CS329Z · L01 学习指南：Introduction — What Are Agentic Systems?

> [!IMPORTANT]
> **官方学习目标（Slide 17）**：*Get familiar with an agent loop on top of LLMs, key components of agents, and open problems about agent training and eval.*  
> **一句话抓住重点**：先分清 **Workflow vs. Agent** 的控制流归属，再记住 **五大组件 + 三层工程观（System / Data / Evals）**，最后牢记 **成本帕累托** 与 **安全红线**。

---

## 🧠 一、核心知识图谱（71 页 Slides 精华）

> [!WARNING]
> **开课第一警示 · 别让 AI 废掉你的调试能力（Slides 14–16）**  
> **Shen & Tamkin (Anthropic, 2026)** 随机对照实验（52 名工程师）：盲目依赖 AI 代写代码的组在后续测验中**低了 17%（约两个绩点档次）**，差距最大处正是核心 **Debugging 能力**。  
> 👉 **铁律：*Use AI to learn how to learn***——每个设计决策都必须能脱稿自证。

```mermaid
flowchart LR
    Env["Environment (外部世界)"] --> Core["LLM Core + Reasoning"]
    Core --> Mem["Memory"]
    Core --> Tools["Tools"]
    Tools --> Env
```

### 1. 五大核心组件速查表（Slides 29–53）

| 组件 | ReAct 映射 | 一句话职责与核心关键词 |
| :--- | :---: | :--- |
| **LLM Core** | `the model` | 基础语言理解与动作决策引擎 |
| **Planning & Reasoning** | `Think[...]` | 更新内部状态的内部动作；**ReAct** 抑制纯 CoT 幻觉；进阶：**Self-Consistency / Reflexion / Multi-Agent Debate / Magentic-One** |
| **Memory** | `traces so far` | 突破窗口限制，按内容分三类：**Episodic（情景事件流）**、**Semantic（提炼知识）**、**Procedural（代码技能库如 Voyager）** |
| **Tools** | `Act:` | 4 步解剖：**`Select` → `Arguments` → `Validate`（约束解码）→ `Execute`（沙箱）**；演进：**Toolformer → Gorilla → MCP** |
| **Environment** | `Obs:` | 外部世界（OS、Shell、浏览器、数据库、App） |

### 2. 核心分水岭：Workflow vs. Autonomous Agent（Slides 55–56）

| 对比维度 | ⚙️ Workflow（固定工作流） | 🤖 Autonomous Agent（自主智能体） |
| :--- | :--- | :--- |
| **谁决定下一步** | **代码写死步骤**（确定性编排） | **LLM 动态决定步骤**（循环自主探索） |
| **代表系统** | `Agentless`、`AlphaCode 2`（采样百万方案再打分） | `SWE-agent`、`Claude Code` |
| **工程权衡** | 成本可控、易测试、错误不发散；面对开放任务受限 | 极高灵活度；但**错误指数累积**、易上下文漂移 |

### 3. 五大开放挑战（Slides 61–70）

| 挑战 | 核心症结 | 课堂震撼案例 / 关键指标 | 后续深挖 |
| :--- | :--- | :--- | :---: |
| **Reliability 可靠性** | 多步串联下错误指数放大 | 三维度：**Consistency / Robustness / Predictable Failure**；警惕 **Capability-Reliability Gap**（HAL 看板） | L06 / L15 |
| **Training 训练难** | 奖励稀疏、长程信用分配难 | Rollout 轨迹采样极其昂贵 | L09 / L11 |
| **Long-horizon 长程** | 上下文膨胀与目标漂移 | Context Rot、注意力分散、忘记初始目标 | L02 / L06 / L07 |
| **Safety 安全防线** | **Task Completion ≠ Safety Compliance** | 视觉弹窗对抗攻击成功率 **87%**；**PrivacyLens** 隐私泄露；**Reward Tampering**；**Multi-agent Collusion** | L17 |
| **Evaluation 评测难** | 只追单维准确率导致过度设计 | **Kapoor et al. (2025)**：简单重试基线常以 **1/50 成本**打平复杂 SOTA 框架 → 必须看 **Cost-Accuracy 帕累托前沿** | L10 / L13–16 |

<details>
<summary><b>📜 展开速览：Agent 演进简史（1973–2026，Slides 18–27）</b></summary>

1. **符号与分布式起源（1973–1986）**：Hewitt 等人提出 **Actor Formalism**（1973）→ Contract Net Protocol（1980）→ Minsky《Society of Mind》（1986）。
2. **经典定义（1990s）**：Wooldridge & Jennings（1995）四特性（**自主性、协作性、反应性、主动性**）；Russell & Norvig（1995）“传感器感知 + 执行器行动”。
3. **强化学习时代（1998–2015）**：Sutton & Barto Agent-Environment Loop → DQN（2015）。
4. **LLM 时代爆发（2020–至今）**：GPT-3 ICL → MRKL（2022）→ **ReAct（2022.10）** → ChatGPT / GPT-4 / BabyAGI / AutoGPT（2023）→ Agentic Capability 跃迁。

</details>

---

## 🗺️ 二、L01 怎么学（按顺序 4 步走）

### Step 1 · 带着 5 个锚点问题看课（⏱️ 90 min）
对照 [YouTube 视频](https://youtu.be/DGI4vucR71w) 与 [lecture01.pdf](https://web.stanford.edu/class/cs329z/slides/lecture01.pdf)，边看边找答案：
1. 为什么 `AlphaCode 2` 算 **Workflow**，而 `SWE-agent` 算 **Agent**？
2. 若单步准确率 `90%`、连走 `10` 步无纠错，端到端成功率只剩多少？（`0.9¹⁰ ≈ 34.9%`）
3. `ReAct` 如何解决纯 `CoT` 的幻觉问题（*Apple Remote → Front Row* 案例）？
4. `Episodic / Semantic / Procedural` 三类记忆的 Write / Read 机制有何区别？
5. 为什么“模型能力变强”并不自动等于“Agent 足够可靠”？

### Step 2 · 按优先级精读 3 篇官方必读文献（⏱️ 90 min）

| 顺序 | 必读文献 | 耗时 | 必抓核心要点 |
| :---: | :--- | :---: | :--- |
| **①** | [The Shift from Models to Compound AI Systems](https://bair.berkeley.edu/blog/2024/02/18/compound-ai-systems/) *(Zaharia et al., BAIR 2024)* | `20 min` | 为什么单靠大模型不够？复合系统的 4 大新工程难题 |
| **②** | [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/) *(Lilian Weng, 2023)* | `25 min` | 速览 Planning / Memory / Tool Use 经典图谱 |
| **③** | [AI Agents That Matter](https://arxiv.org/abs/2407.01502) *(Kapoor et al., TMLR 2025)* | `45 min` | **本讲最重磅！** 批判唯准确率论、**Cost-Accuracy 帕累托前沿**与 Holdout 过拟合 |

### Step 3 · 真实代码落位（⏱️ 30 min）
打开你当前仓库的 `claude-200line/` 或 `agent-scratch(cs2680)/assignment2/`，逐行标注 **LLM Core / Reasoning / Memory / Tools(4步) / Environment** 各自对应的代码位置。

### Step 4 · 完成下方产出与通关 Checklist（⏱️ 30 min）

---

## ✅ 三、你需要完成什么（点击展开任务卡，写入 `L01_NOTES.md`）

<details open>
<summary><b>📌 必做 1 · 6 道闭卷口试自测题（检验是否真懂）</b></summary>

合上 Slides，每题用 3～5 句话答在 `cs329z/L01/L01_NOTES.md`：
1. **概念辨析**：一句话讲清 Compound AI System、Workflow、Autonomous Agent 的包含与区别，各举 1 例。
2. **边界划分**：拆解最小 Coding Agent 的 5 个组件时，**Memory** 和 **Environment** 的边界在哪里？
3. **工具解剖**：Tool Call 的 4 个步骤是什么？哪步适合做**约束解码**？哪步必须做**沙箱隔离**？
4. **帕累托权衡**：复杂多步反思 Agent 准确率高 2% 但费用贵 20 倍，按《AI Agents That Matter》如何评判？
5. **可靠性三维度**：各举一个反例说明 Consistency、Robustness、Predictable Failure Modes 分别测什么。
6. **安全盲区**：为什么评测集 100% 通过的 Agent 上线仍可能出事故？写出 L01 提到的至少 2 种安全失效场景。

</details>

<details>
<summary><b>📌 必做 2 · 4 个业务场景 Workflow vs. Agent 选型表</b></summary>

将下表复制到 `L01_NOTES.md` 填写选型（`单次 LLM / 纯代码`、`固定 Workflow`、`自主 Agent`）与理由：

| 业务场景 | 你的选型 | 核心理由（不确定性 / 容错成本 / 性价比） |
| :--- | :---: | :--- |
| **A.** 每天定时把 50 封客户邮件按 5 个固定类别打标并入库 | *待填* | *待填* |
| **B.** 给大型开源仓库提 PR，修复描述模糊、需跨文件定位与反复跑单测的 Bug | *待填* | *待填* |
| **C.** 将 PDF 财报按固定模板抽 12 个财务字段，并用 Python 校验勾稽关系 | *待填* | *待填* |
| **D.** 自主调研“2026 主流开源向量数据库选型”，查资料对比并撰写技术报告 | *待填* | *待填* |

</details>

<details>
<summary><b>📌 必做 3 · 种下 Course Project 选题种子（可复制模板）</b></summary>

提前用 **System / Data / Evals** 三层框架写 2～3 个想做的 Agent 想法：

```markdown
### 项目想法 #1：<一句话名称>
- **Problem**：解决什么真实痛点？为什么不能用普通脚本或固定 Workflow 搞定？
- **System**：核心需要哪些工具（Tools）、运行环境（Env）和记忆（Memory）？
- **Data**：测试任务与输入数据从哪里获取？（拒绝“手动编 2 个例子”）
- **Evals**：如何自动化/客观衡量成败？（代码校验 / LLM Judge / 成本与耗时指标）
```

</details>

<details>
<summary><b>⭐ 选做加分项 &amp; 课堂延伸资料直链</b></summary>

- **代码解剖**：把本仓库 `claude-200line/` 的核心代码映射到 L01 的 5 大组件。
- **数据直觉**：打开 [Princeton HAL Reliability Dashboard](https://hal.cs.princeton.edu/reliability/) 观察前沿模型“能力 vs. 可靠性”真实差距。
- **课堂点名延伸资料**：
  - [Anthropic (2026): AI Assistance and Coding Skills](https://www.anthropic.com/research/AI-assistance-coding-skills)
  - [HarnessAudit Bench](https://harnessaudit.github.io/) · [Anthropic: Reward Tampering](https://www.anthropic.com/research/reward-tampering)
  - [Pop-up Attacks on VLM Agents (arXiv:2411.02391)](https://arxiv.org/abs/2411.02391) · [PrivacyLens (NeurIPS 2024)](https://arxiv.org/abs/2409.00138)
  - [METR (2026): Multi-agent Collusion Investigation](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/#core-takeaways-about-this-incident)
  - 学生拓展视频：Minxuan Cao — [Context Language Models](https://youtu.be/jtp9G5dfpXw)

</details>

### 🏁 L01 通关验收 Checklist

- [ ] **看课**：看完 Lecture 01 视频并通读 71 页 `lecture01.pdf`
- [ ] **精读**：读完 3 篇官方必读文献（Compound AI / Lilian Weng / *AI Agents That Matter*）
- [ ] **输出**：完成 `cs329z/L01/L01_NOTES.md`（6 道闭卷题 + 4 场景选型表 + 2～3 个项目种子）
- [ ] **环境**：确认本地 `uv` 已安装可用，为后续 L05 与 HW1 铺路
