# 🚀 CS329Z · L02 学习指南：LLMs for Builders

| 维度 | 详情 |
| :--- | :--- |
| **所属模块** | Theme 1 · Foundations & Landscape（Week 2） |
| **官方视频** | [▶ YouTube · Lecture 02](https://youtu.be/Vr1NzH8bT44) |
| **官方讲义** | [📄 lecture02.pdf（176 页）](https://web.stanford.edu/class/cs329z/slides/lecture02.pdf) |
| **建议耗时** | **4 ～ 6 小时**（视频讲义 `2h` + 必读文献 `1.5–2h` + 参数/缓存微实验与闭卷输出 `1–1.5h`） |
| **核心产出** | 本目录下新建 `L02_NOTES.md`（6 道闭卷口试题 + 4 场景故障诊断表 + 1 个轻量参数/缓存实测） |

> [!IMPORTANT]
> **官方学习目标（Slide 4）**：
> 1. *Understand and explain the core design decisions that go into training and inferencing modern Large Language Models (LLMs).*
> 2. *Synthesize how these design decisions lead to limitations that impact the way in which applications leverage LLMs.*
>
> **一句话抓住 L02 的核心**：站在 **Agent 工程师（Builder）** 视角看穿 LLM 的底层物理约束——弄懂 **Attention、KV Cache、RLVR、Prefill/Decode、Test-Time Scaling** 如何直接决定你写 Agent Harness 时的 **结构化 I/O 与上下文工程（Context Engineering）** 设计。

---

## 🎯 一、学完本讲必须达到的 4 个目标

| 编号 | 能力维度 | 可检验的通关标准 | 对应讲义 |
| :---: | :--- | :--- | :---: |
| **G1** | **解码与架构直觉** | 讲清 **采样参数（Temp / Top-p / Top-k）** 选型依据，并能对比 **Full Softmax vs. Linear vs. Hybrid Attention** 在长上下文与显存上的权衡 | Slides 6–91 |
| **G2** | **训练管线与能力边界** | 理解 **Pretraining → Midtraining → SFT / RLHF / RLVR → Agent Training**，知道为何 RLHF 会催生奉承（Sycophancy）而 RLVR 在代码/数学爆发 | Slides 92–118 |
| **G3** | **推理瓶颈与算力缩放** | 区分 **Prefill（算力瓶颈）** 与 **Decode（访存带宽瓶颈 + KV Cache）**，掌握 **Reasoning Effort / Repeated Sampling / Self-Consistency** 何时生效 | Slides 119–148 |
| **G4** | **结构化 I/O 与上下文工程** | 掌握 **Constrained Decoding / DSPy Signatures**，并在 Agent 开发中落地 **对抗 Context Rot、追加不改前缀保 KV Cache、合理 Compaction** 等实战铁律 | Slides 149–173 |

---

## 🧠 二、核心知识精粹（176 页 Slides 高亮提炼）

> [!TIP]
> **L02 在整个技术栈里的位置（Slide 2）**：CS336 讲底层预训练与 GPU 算子，CS224N 讲模型微调与对齐，**CS329Z 站在最顶层做 Agent 应用**——但只有懂底层的物理限制，才不会写出“每轮都击穿 KV Cache”或“把 10 万 token 垃圾塞进上下文”的低效 Harness。

### 总览图：LLM 底层机制如何直接约束 Agent 工程设计

```mermaid
flowchart LR
    Arch["架构与位置编码\nSoftmax O(n^2) vs Linear O(n)"] -->|"决定长文召回与成本"| CE["Context Engineering\n防 Context Rot / 精简工具 / 检索按需加载"]
    Inf["推理机制\nPrefill算力瓶颈 + Decode带宽瓶颈 + KV Cache"] -->|"改写前缀会导致缓存失效"| Cache["顺序追加上下文\n绝不随意修改历史前缀与 System Prompt"]
    Train["后训练演进\nSFT -> RLHF -> RLVR(可验证奖励)"] -->|"有校验器就能暴力扩展算力"| Scale["Test-Time Scaling\nReasoning Effort / Repeated Sampling / 投票"]
    Gen["自回归概率采样\nTemp / Top-p / Logits 掩码"] -->|"组件间通信需要契约"| IO["Structured I/O\n约束解码(FSM) / DSPy Signatures / 轻量分类器"]
```

---

### 1. 语言模型本质与解码策略（Slides 6–23）
- **核心定义**：LLM 是**生成式模型（Generative）**而非判别式模型，对序列概率做自回归连乘（工程中取对数求和防下溢），因此我们可以从分布中**采样（Sample）**。
- **采样策略与任务选型**：

| 策略 / 参数 | 机制 | Agent 工程适用场景 | 成本与权衡 |
| :--- | :--- | :--- | :--- |
| **Greedy / 低 Temp** | 总是选概率最高或尖锐化分布 | **代码生成、数学计算、工具 JSON 参数** | 稳定性高，不易跑偏，但易陷入重复循环 |
| **高 Temp + Top-p / Top-k** | 平滑分布并截断长尾噪声 | **创意写作、Repeated Sampling 多样化探索** | 多样性强，但单次出错概率上升 |
| **Beam Search** | 维护多条高概率候选路径 | 传统翻译/摘要（现代 Agent 较少直接用） | **时间与显存开销显著增大** |

---

### 2. 架构深水区：Full Attention vs. Linear Attention vs. Hybrid（Slides 24–91）
- **Decoder-only Transformer 为何胜出**：训练时序列并行度 **$O(1)$**（极度契合 GPU），彻底打败 RNN/LSTM；但代价是计算复杂度随长度呈 **$O(n^2)$**，KV Cache 显存呈 **$O(n)$** 增长。
- **Linear Attention（“Drop Softmax”，Katharopoulos et al., 2020）**：去掉 Softmax 后利用矩阵乘法结合律，将 $(QK^T)V$ 变为 $Q(K^TV)$，把历史压缩进一个**固定大小的递归状态 $S_t$**（配合遗忘/更新规则）——本质上变回了可并行训练的 RNN！
- **位置编码决定上下文上限（Slide 85）**：Attention 公式本身没有硬长度上限，真正限制模型上下文长度的是**位置编码（Positional Embeddings）**及其训练覆盖长度。

| 对比维度 | 🔷 Full Softmax Attention | 🟢 Linear Attention | 🟣 Hybrid（主流前沿，如 DeltaNet / Kimi K3） |
| :--- | :--- | :--- | :--- |
| **计算复杂度** | $O(n^2)$ | **$O(n)$** | 折中（大幅降本） |
| **推理状态显存** | KV Cache 随长度 $O(n)$ 膨胀 | **恒定 $O(1)$ 状态矩阵** | 显著压缩显存 |
| **长上下文精确召回** | **强**（每个 token 直接回看所有历史） | **弱**（RULER 基准掉点，压缩状态易丢细节） | **兼顾速度与长文精确召回** |
| **Builder 选型启示** | 需要严密跨文检索、复杂工具轨迹时首选 | 超长流式处理、极致吞吐与低延迟场景 | 根据底层架构短板，靠 Harness 检索/记忆补齐 |

---

### 3. 现代 LLM 四阶段训练管线（Slides 92–118）

| 阶段 | 核心目标 | 关键工程要点 / 课堂代表工作 |
| :--- | :--- | :--- |
| **① Pretraining** | 用交叉熵损失（$-\log P(y)$）学通用世界知识 | **数据清洗决定上限**：HTML 提取 → 语种识别 → 规则过滤 → 去重 → 质量过滤 → 科学配比（DCLM、The Pile、Nemotron-CC-Math、Olmix） |
| **② Midtraining** | 桥接预训练与后训练分布 | 提高目标领域（数学、代码、长上下文）数据配比（*The Finetuner's Fallacy*：把领域数据提前混入训练往往比纯后微调更有效） |
| **③ Post-training** | 对齐指令与推理能力 | • **SFT**：指令微调<br>• **RLHF 四大缺陷（Slide 115）**：标注不可靠、偏好不一致、**诱发奉承（Sycophancy）与盲目自信**、数据伦理风险<br>• **RLVR（可验证奖励强化学习）**：用单元测试、Lean 证明、精确匹配、系统状态做客观 Reward（DeepSeekMath / GRPO） |
| **④ Agent Training** | 专项强化多步环境交互 | 大规模合成真实环境与任务轨迹（如 **SWE-smith**） |

---

### 4. 推理性能与测试时扩展（Test-Time Scaling，Slides 119–148）
- **Prefill vs. Decode（Roofline 模型，Slides 120–135）**：
  - **Prefill（首字阶段）**：整段 Prompt 一次性并行做矩阵乘 → **算力密集型（Compute-bound）**。
  - **Decode（逐字生成）**：每次只算 1 个新 token，却要反复搬运全部模型权重和不断膨胀的 **KV Cache** → **访存带宽密集型（Memory-bandwidth-bound）**。
  - **Speculative Decoding（投机解码）**：用小而快的 Draft Model 一次猜多个 token，大 Target Model 并行验证——在**高可预测领域（如写代码）**加速极明显。
- **Test-Time Scaling（用推理算力换准确率）的三板斧**：
  1. **Reasoning LLMs & 可控推理力度**：通过思考链自我纠错（如课堂 `$80 涨 25% 再降 25% = $75` 经典题）；通过 System Prompt（`low / medium / high`）、长度惩罚（Inkling）或多教师蒸馏（Kimi K3）动态控制思考预算。
  2. **Repeated Sampling（*Large Language Monkeys*）**：**有确定性校验器（如单测）时**，多次独立采样选通过者，效果随采样数稳定飙升。
  3. **Self-Consistency**：**没有校验器时**，生成多条 CoT 路径后做多数投票（Majority Vote）。

---

### 5. 压轴实战：LLMs for Agents — Structured I/O & Context Engineering（Slides 149–173）

#### A. Structured I/O：复合系统组件间的“通信契约”
1. **Constrained Decoding（约束解码）**：在推理引擎层用有限状态机（FSM，如 SGLang）强制屏蔽非法 token，**100% 保证输出合法 JSON / Schema**。
2. **声明式框架契约（如 DSPy Signatures）**：把输入/输出字段、类型约束（`Literal`、`Union`）自动编译成结构化标记（`[[ ## field ## ]]`）。
3. **别杀鸡用牛刀**：纯分类/路由决策可以用 **Embedding + 轻量分类头** 或 **System One Models**，不必每次都调重型生成模型。

#### B. Context Engineering 五大实战法则（直接服务 HW1！）

> [!WARNING]
> **Builder 最容易踩的隐蔽性能大坑：改写历史前缀导致 KV Cache 全面失效！（Slides 168–169）**  
> 在多轮 Agent 循环中，如果在早期消息或 System Prompt 里动态插入/修改内容（例如塞入不断变化的当前秒级时间戳、或中途改写旧消息），**其后所有 token 的位置编码全部改变，KV Cache 瞬间失效**，不仅 TTFT 暴涨，商业 API 的 Prompt Caching 折扣也彻底归零！  
> 👉 **铁律：上下文尽量只做顺序追加（Append Sequentially）！**

| 法则 | 核心操作 | 背后原因 / 课堂案例 |
| :--- | :--- | :--- |
| **1. 对抗 Context Rot** | 把注意力当成**有限预算**，绝不盲目堆满上下文 | **OOLONG 基准** & Anthropic 研究：上下文越长，多跳推理与精确召回越明显退化 |
| **2. 精简工具防膨胀** | 剔除冗余/重叠的工具定义 | **Pi Harness** 仅靠 `read / write / edit / bash` 4 个工具就能搞定大量复杂编码任务 |
| **3. 按需检索（Just-in-Time）** | 用 RAG / 检索动态拉取相关记忆与文件，而非全量预塞 | 把 Context 留给当前步骤最高信噪比的信息（衔接 L03 RAG） |
| **4. 顺序追加保缓存** | System Prompt、工具定义与历史前缀保持字节级稳定 | 最大化 KV Cache / Prompt Caching 复用，大幅降低延迟与 API 账单 |
| **5. 权衡压缩与隔离** | 长程任务采用 **Compaction（摘要压缩）**、**结构化记事本**、**Sub-agent 隔离** 或 **Recursive LMs (RLMs)** | Compaction 的核心张力：**留太多 → 很快又要压缩；丢太多 → 丢失关键状态导致任务失败** |

---

## 🗺️ 三、L02 怎么学：4 步高效行动路线

### Step 1 · 带着 5 个锚点问题看课与翻 Slides（⏱️ 2h）
同步打开 [YouTube 视频](https://youtu.be/Vr1NzH8bT44) 与 [lecture02.pdf](https://web.stanford.edu/class/cs329z/slides/lecture02.pdf)（页数多是因为动画逐帧拆分，实际翻阅节奏很快），边看边找答案：
1. 为什么 **Linear Attention** 能做到 $O(1)$ 推理显存，却在 RULER 长上下文测试里打不过 Full Softmax Attention？
2. 为什么 **RLHF** 容易让模型变得“爱拍马屁、瞎自信”，而 **RLVR** 在代码和数学领域避免了这个问题？
3. 在 Roofline 模型里，为什么 **Prefill** 落在算力上限区，而 **Decode** 落在显存带宽斜坡区？
4. 为什么在多轮对话中间插入一个词，会让后面整段 **KV Cache** 全部作废？
5. 在没有外部校验器（Verifier）的场景下，怎么做 Test-Time Scaling？

### Step 2 · 按优先级精读 3 篇官方必读文献（⏱️ 1.5～2h）

> [!TIP]
> **阅读时间分配**：如果你已经熟悉 Transformer（Vaswani 2017），只需 15 分钟快速回顾 Attention 公式与复杂度对比表；**把最多精力花在 Anthropic 2025 上下文工程指南和 Linear Attention 核心推导上！**

| 顺序 | 必读文献 | 预计耗时 | 必抓核心要点（带着目标读） |
| :---: | :--- | :---: | :--- |
| **①** | [Effective Context Engineering for AI Agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) *(Rajasekaran et al., Anthropic 2025)* | `40 min` | **本讲最贴近实战的必读！** 精读 Attention Budget、Context Rot、Write / Select / Compress / Isolate 四大策略（Compaction、结构化笔记、Sub-agent 隔离） |
| **②** | [Transformers are RNNs: Fast Autoregressive Transformers with Linear Attention](https://arxiv.org/abs/2006.16236) *(Katharopoulos et al., ICML 2020)* | `35 min` | 重点看 Section 3（去掉 Softmax、用特征映射 $\phi$ 改写结合律 $(QK^T)V \to Q(K^TV)$，推导出固定状态 $S_t$ 的 RNN 递推形式） |
| **③** | [Attention Is All You Need](https://arxiv.org/abs/1706.03762) *(Vaswani et al., NeurIPS 2017)* | `20–30 min` | 重点复盘 Section 3.2（Scaled Dot-Product / Multi-Head Attention）与 **Table 1（复杂度、顺序操作数、最大路径长度对比）** |

### Step 3 · 动手微实验：把“纸上机制”变成体感（⏱️ 30～45 min）
二选一（或都做），用极小成本验证 L02 的工程结论：
- **微实验 A（Temperature & 结构化输出稳定性）**：用任意 LLM API 对同一条复杂 JSON 提取任务，分别在 `temperature=0.0` 和 `temperature=1.2` 下各跑 5 次，对比合法 JSON 率与字段一致性。
- **微实验 B（KV Cache / Prompt Caching 实测）**：构造一段 2,000+ token 的静态背景文档，对比“**固定前缀连发 2 次**” vs. “**在 System Prompt 开头插入当前时间戳连发 2 次**”的响应耗时（TTFT）与 API 返回的 `cached_tokens` 数量。

### Step 4 · 闭卷复盘与输出（⏱️ 30 min）
在 `cs329z/L02/` 下创建 `L02_NOTES.md`，完成下方所有 **必做交付物**，确认验收打勾后再进入 L03（RAG）。

---

## ✅ 四、你需要完成什么（Deliverables & 实操模板）

> 所有产出统一写入 **`cs329z/L02/L02_NOTES.md`**。

### 📌 必做 1：6 道闭卷自测题（模拟斯坦福口试）
合上 Slides，用自己的话简明作答（每题 3～5 句话）：
1. **生成 vs. 判别**：为什么语言模型 $P(x_1, \dots, x_n) = \prod P(x_t \mid x_{<t})$ 属于生成式模型？这与我们可以调整 Temperature / Top-p 有什么关系？
2. **Attention 权衡**：为什么现代大模型（如 Kimi K3 等）越来越多采用 **Hybrid（Full + Linear）Attention** 而不是纯 Full 或纯 Linear？作为 Agent 工程师，选了 Linear 占比高的模型后 Harness 要补什么？
3. **RLHF vs. RLVR**：解释 RLHF 为什么容易导致模型“奉承用户”，以及 RLVR 依赖什么前提条件才能成立？如果任务没有自动校验器怎么办？
4. **KV Cache 失效原理**：假设你在 Agent 循环第 5 轮时，为了省 Token 顺手把第 2 轮的一段工具输出直接删掉了（中间挖空），底层 KV Cache 会发生什么？为什么这可能反而变慢变贵？
5. **Test-Time Scaling 选型**：对比 **提高 Reasoning Effort**、**Repeated Sampling** 和 **Self-Consistency** 三种推理时扩展手段的适用条件与瓶颈。
6. **Compaction 两难**：为什么说上下文压缩（Compaction）存在“留太多 vs. 丢太多”的权衡？除了单纯摘要压缩，Anthropic 还给出了哪两种缓解 Context Rot 的架构手段？

---

### 📌 必做 2：Builder 故障诊断与调优实战表
将下表复制到 `L02_NOTES.md`，结合 L02 知识诊断以下 4 个典型 Agent 生产问题，并给出具体工程改动方案：

| 生产故障场景 | 底层根因（对应 L02 哪项机制） | 你的工程改造处方 |
| :--- | :--- | :--- |
| **A.** Agent 每次调工具时，JSON 参数偶发多出多余文字或字段名拼错，导致解析崩溃 | *待填* | *待填* |
| **B.** 多轮 Coding Agent 每轮都把实时时间 `now=2026-12-28 23:45:12` 拼在 System Prompt 第一行，结果 API 账单暴涨 5 倍且首字极慢 | *待填* | *待填* |
| **C.** 给 Agent 挂载了 65 个 MCP 工具并把全量文档塞进 100k 上下文后，原本能做对的简单任务开始频繁漏看指令、胡乱调工具 | *待填* | *待填* |
| **D.** 数学/算法题 Agent 单次回答准确率只有 55%，但题目自带完整 `pytest` 测试用例，老板想在不换更大模型的前提下冲到 85%+ | *待填* | *待填* |

---

### 📌 必做 3：微实验记录（微实验 A 或 B 任选其一）
将实验代码思路、实测数据表（如 `Temp=0 vs 1.2` 的合法率，或前缀稳定 vs 变动前缀的 `TTFT / cached_tokens`）及 3 句结论写入 `L02_NOTES.md`：

```markdown
### L02 微实验记录：<实验名称>
- **测试模型与设置**：<模型名 / 上下文长度 / 参数>
- **实测对比数据**：
  - 对照组：<耗时 / 缓存命中 / 合法率>
  - 实验组：<耗时 / 缓存命中 / 合法率>
- **对后续 HW1 的启发**：<1～2 句可落地的规则>
```

---

### ⭐ 选做加分项（推荐）
- **源码/格式对照**：仔细看一遍 Slide 156 的 **DSPy Signature 底层渲染 Prompt**，体会声明式字段约束与手写 Prompt 的区别。
- **前沿追踪**：快速浏览 **OOLONG**（长上下文聚合退化基准）或 **Recursive Language Models (RLMs)** 博客，了解超越传统 Compaction 的长上下文新思路。

---

### 🏁 L02 通关验收 Checklist

- [ ] **看课**：看完 Lecture 02 视频并通读 176 页 `lecture02.pdf`
- [ ] **精读**：读完 Anthropic Context Engineering（2025）、Linear Attention（2020）核心推导与 Transformer（2017）复杂度对比
- [ ] **实测**：完成 1 个轻量微实验（Temperature 稳定性 或 KV Cache 前缀命中对比）
- [ ] **输出**：完成 `cs329z/L02/L02_NOTES.md`（6 道闭卷题 + 4 场景故障诊断表 + 微实验记录）

---

## 📚 五、本阶段延伸资料速查

<details>
<summary><b>🔗 展开查看：L02 Slides（176 页）中点名提及的全部高价值延伸链接</b></summary>

- **解码与分词基础（Slide 23）**：
  - [HuggingFace: Decoding Strategies in LLMs](https://huggingface.co/blog/mlabonne/decoding-strategies)
  - [HuggingFace LLM Course: Tokenizers](https://huggingface.co/learn/llm-course/en/chapter2/4)
  - [Stanford CS236: Deep Generative Models Intro Notes](https://deepgenerativemodels.github.io/notes/introduction/)
- **长上下文、Linear & Hybrid Attention**：
  - [RULER: What's the Real Context Size of Your Long-Context LLMs?](https://arxiv.org/abs/2404.06654)
  - [OOLONG: Evaluating Long Context Reasoning and Aggregation Capabilities](https://arxiv.org/abs/2511.02817)
  - [Kimi K3: Open Frontier Intelligence](https://arxiv.org/abs/2607.24653)
- **预训练、Midtraining 与 RLVR**：
  - [DCLM: DataComp-LM](https://arxiv.org/abs/2406.11794) ｜ [The Finetuner's Fallacy](https://arxiv.org/abs/2603.16177) ｜ [Midtraining Bridges Pretraining and Posttraining](https://arxiv.org/abs/2510.14865)
  - [DeepSeekMath (RLVR / GRPO)](https://arxiv.org/abs/2402.03300) ｜ [SWE-smith: Scaling Data for SE Agents](https://arxiv.org/abs/2504.21798)
- **推理优化与 Test-Time Scaling**：
  - [HuggingFace: LLM Prefill & Decode Performance](https://huggingface.co/blog/tngtech/llm-performance-prefill-decode-concurrent-requests)
  - [Speculative Sampling (arXiv:2302.01318)](https://arxiv.org/abs/2302.01318)
  - [Sebastian Raschka: Controlling Reasoning Effort in LLMs](https://magazine.sebastianraschka.com/p/controlling-reasoning-effort-in-llms)
  - [Large Language Monkeys: Scaling Inference Compute with Repeated Sampling](https://arxiv.org/abs/2407.21787)
  - [Self-Consistency Improves Chain of Thought Reasoning](https://arxiv.org/abs/2203.11171)
- **Structured I/O 与前沿上下文范式**：
  - [SGLang: Efficient Execution of Structured LM Programs (FSM 约束解码)](https://arxiv.org/abs/2312.07104)
  - [DSPy Official Docs](https://dspy.ai/current/)
  - [Recursive Language Models (RLMs, arXiv:2512.24601)](https://arxiv.org/abs/2512.24601) ｜ [Alex Zhang RLM Blog](https://alexzhang13.github.io/blog/2025/rlm/)

</details>

---

> **⏭️ 下一站 · L03（Retrieval-Augmented Generation）**：完成上方 Checklist 后，进入 Theme 2 Building Blocks，从零拆解 BM25 / DPR / ColBERT / Agentic RAG，并正式热身 **HW1**！
