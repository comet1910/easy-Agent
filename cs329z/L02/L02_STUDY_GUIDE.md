# CS329Z · L02 学习指南：LLMs for Builders

> [!IMPORTANT]
> **官方学习目标（Slide 4）**：理解现代 LLM 训练与推理的核心设计决策，并**综合推导出这些底层限制如何直接决定上层 Agent 应用与 Harness 的工程设计**。  
> **一句话抓住重点**：记住四条因果链——**Attention 决定长文召回与成本**、**KV Cache 决定前缀绝不能乱改**、**RLVR 决定有校验器就能暴力扩展推理算力**、**Context Rot 决定注意力必须当有限预算来管**。

---

## 🧠 一、核心知识图谱（176 页 Slides 精华）

```mermaid
flowchart LR
    Arch["架构与位置编码"] --> CE["Context Engineering"]
    Inf["Prefill / Decode + KV Cache"] --> Cache["顺序追加保缓存"]
    Train["SFT -> RLHF -> RLVR"] --> Scale["Test-Time Scaling"]
    Gen["自回归采样"] --> IO["Structured I/O"]
```

### 1. 解码策略 & Attention 架构选型（Slides 6–91）
- **生成式采样权衡**：代码/数学/工具 JSON 用**低 Temperature / Greedy** 保稳定；创意探索或 Repeated Sampling 用**高 Temp + Top-p/Top-k** 增多样性；Beam Search 开销大少用于现代 Agent。
- **上下文长度真相（Slide 85）**：限制长度的不是 Attention 公式本身，而是**位置编码（Positional Embeddings）**及其训练覆盖长度。

| 对比维度 | 🔷 Full Softmax Attention | 🟢 Linear Attention ("Drop Softmax") | 🟣 Hybrid（主流前沿，如 DeltaNet / Kimi K3） |
| :--- | :--- | :--- | :--- |
| **计算 & 显存** | 计算 $O(n^2)$ · KV Cache 随长度 $O(n)$ 膨胀 | 计算 **$O(n)$** · 递归状态 $S_t$ 恒定 **$O(1)$** | 折中，大幅降本提速 |
| **长文精确召回** | **强**（每个 token 直连全部历史） | **弱**（RULER 基准掉点，压缩状态易丢细节） | **兼顾高吞吐与长文精确召回** |
| **Builder 启示** | 复杂多步工具轨迹首选 | 超长流式低延迟场景 | 选 Linear 占比高的模型时需靠 RAG/记忆补齐 |

### 2. 四阶段训练管线 & 推理缩放（Slides 92–148）

| 维度 | 核心机制 | Builder 必懂的关键结论 |
| :--- | :--- | :--- |
| **Pretraining + Midtraining** | 交叉熵 $-\log P(y)$ + 数据清洗配比（DCLM / Olmix） | 领域数据提前混入 Midtraining 往往胜过纯后期微调（*The Finetuner's Fallacy*） |
| **RLHF vs. RLVR** | 人类偏好对齐 vs. **可验证奖励强化学习** | RLHF 易诱发**奉承（Sycophancy）与盲目自信**；**RLVR** 用单测/证明/精确匹配做客观奖励（DeepSeekMath/GRPO），在代码和数学爆发 |
| **Prefill vs. Decode** | Roofline 模型 + KV Cache + Speculative Decoding | **Prefill 是算力瓶颈**，**Decode 是显存带宽瓶颈**；投机解码在代码等高可预测领域提速极明显 |
| **Test-Time Scaling** | Reasoning Effort · Repeated Sampling · Self-Consistency | **有校验器**优先 Repeated Sampling（*Large Language Monkeys*）；**无校验器**用 Self-Consistency 多数投票 |

### 3. 压轴实战：Structured I/O & Context Engineering 五大铁律（Slides 149–173）

> [!WARNING]
> **Builder 最隐蔽的性能与账单杀手：改写历史前缀击穿 KV Cache！（Slides 168–169）**  
> 在多轮 Agent 循环中，若在 System Prompt 开头插入不断变化的实时时间戳，或中途删改早期消息，**其后所有 token 的位置编码全部改变，KV Cache 瞬间作废**，首字延迟飙升且 Prompt Caching 折扣归零！  
> 👉 **铁律：永远保持静态前缀稳定，上下文只做顺序追加（Append Sequentially）！**

| 实战模块 | 核心策略 | 课堂代表方案 / 权衡要点 |
| :--- | :--- | :--- |
| **Structured I/O** | 组件间必须有强契约，别杀鸡用牛刀 | ① **FSM 约束解码**（SGLang 保证 100% 合法 JSON）② **DSPy Signatures** ③ 简单路由用 **Embedding 分类器 / System One Models** |
| **Context Engineering** | 把注意力当成**有限预算**对抗 **Context Rot**（OOLONG 基准） | ① **精简工具防膨胀**（Pi 仅 4 个工具：`read/write/edit/bash`）<br>② **按需检索（Just-in-Time）** 代替全量预塞<br>③ **顺序追加保 KV Cache**<br>④ **Compaction / 结构化笔记 / Sub-agent 隔离 / RLMs**：压缩留太多很快再爆，丢太多丢关键状态 |

---

## 🗺️ 二、L02 怎么学（按顺序 4 步走）

### Step 1 · 带着 5 个锚点问题看课与翻 Slides（⏱️ 2h）
同步打开 [YouTube 视频](https://youtu.be/Vr1NzH8bT44) 与 [lecture02.pdf](https://web.stanford.edu/class/cs329z/slides/lecture02.pdf)（176 页含大量逐帧动画，翻阅很快）：
1. 为什么 **Linear Attention** 能做到 $O(1)$ 推理显存，却在 RULER 长上下文测试掉点？
2. 为什么 **RLHF** 易催生“爱拍马屁”，而 **RLVR** 避开了这个问题？
3. 在 Roofline 模型中，为什么 **Prefill** 受算力限制，而 **Decode** 受显存带宽限制？
4. 为什么在多轮对话中间修改一个词，会让后续整段 **KV Cache** 失效？
5. 没有外部校验器（Verifier）时，如何做 Test-Time Scaling？

### Step 2 · 按优先级精读 3 篇官方必读文献（⏱️ 90 min）

| 顺序 | 必读文献 | 耗时 | 必抓核心要点 |
| :---: | :--- | :---: | :--- |
| **①** | [Effective Context Engineering for AI Agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) *(Anthropic, 2025)* | `35 min` | **本讲最贴近实战！** 吃透 Attention Budget、Context Rot、Write/Select/Compress/Isolate 四大策略 |
| **②** | [Transformers are RNNs: Linear Attention](https://arxiv.org/abs/2006.16236) *(Katharopoulos et al., ICML 2020)* | `35 min` | 重点看 Section 3：利用结合律 $(QK^T)V \to Q(K^TV)$ 推导出固定状态 $S_t$ 递推 |
| **③** | [Attention Is All You Need](https://arxiv.org/abs/1706.03762) *(Vaswani et al., NeurIPS 2017)* | `20 min` | 快速复盘 Section 3.2 与 **Table 1（复杂度与顺序操作数对比）** |

### Step 3 · 动手微实验：二选一跑出真实体感（⏱️ 30 min）
- **微实验 A**：同一复杂 JSON 提取任务，对比 `temperature=0.0` vs `1.2` 各跑 5 次的合法 JSON 率与一致性。
- **微实验 B**：2,000+ token 静态文档，对比“固定前缀连发 2 次” vs “开头加实时时间戳连发 2 次”的 TTFT 与 `cached_tokens` 命中数。

### Step 4 · 完成下方产出与通关 Checklist（⏱️ 30 min）

---

## ✅ 三、你需要完成什么（点击展开任务卡，写入 `L02_NOTES.md`）

<details open>
<summary><b>📌 必做 1 · 6 道闭卷口试自测题（检验是否真懂）</b></summary>

合上 Slides，每题用 3～5 句话答在 `cs329z/L02/L02_NOTES.md`：
1. **生成 vs. 判别**：为什么 $P(x_1,\dots,x_n)=\prod P(x_t \mid x_{<t})$ 是生成式模型？这与可调节 Temperature / Top-p 有何关系？
2. **Attention 权衡**：为何前沿模型越来越偏好 **Hybrid Attention**？若选了 Linear 占比高的模型，Harness 该怎么补短板？
3. **RLHF vs. RLVR**：解释 RLHF 诱发奉承的根因，以及 RLVR 成立的前提条件；无自动校验器时怎么办？
4. **KV Cache 失效**：Agent 第 5 轮时顺手删掉第 2 轮工具输出（中间挖空），底层 KV Cache 会发生什么？为何反而变慢变贵？
5. **Test-Time Scaling 选型**：对比 **Reasoning Effort**、**Repeated Sampling**、**Self-Consistency** 的适用条件与成本瓶颈。
6. **Compaction 两难**：为何摘要压缩存在“留太多 vs. 丢太多”的张力？除了摘要压缩，Anthropic 还给出哪两种对抗 Context Rot 的手段？

</details>

<details>
<summary><b>📌 必做 2 · 4 个生产故障诊断与调优实战表</b></summary>

将下表复制到 `L02_NOTES.md`，诊断根因并给出工程改造处方：

| 生产故障场景 | 底层根因（对应 L02 机制） | 你的工程改造处方 |
| :--- | :--- | :--- |
| **A.** Agent 调工具时 JSON 参数偶发多出多余文字或字段拼错导致解析崩溃 | *待填* | *待填* |
| **B.** 多轮 Agent 每轮把 `now=2026-12-28 23:45:12` 放 System Prompt 首行，账单暴涨 5 倍且首字极慢 | *待填* | *待填* |
| **C.** 挂载 65 个 MCP 工具并塞入 100k 全量文档后，原本会做的简单任务开始频繁漏指令、乱调工具 | *待填* | *待填* |
| **D.** 算法题 Agent 单次准确率仅 55%，但题目自带完整 `pytest` 用例，不换大模型想冲 85%+ | *待填* | *待填* |

</details>

<details>
<summary><b>📌 必做 3 · 轻量微实验记录模板（可一键复制）</b></summary>

```markdown
### L02 微实验记录：<实验 A 或 B>
- **测试模型与设置**：<模型名 / 上下文长度 / 参数>
- **实测对比数据**：
  - 对照组：<耗时 / 缓存命中 / 合法率>
  - 实验组：<耗时 / 缓存命中 / 合法率>
- **对后续 HW1 的启发**：<1～2 句可直接落地的规则>
```

</details>

<details>
<summary><b>⭐ 选做加分项 &amp; 课堂延伸资料直链（176 页 Slides 精选）</b></summary>

- **解码与分词**：[HuggingFace Decoding Strategies](https://huggingface.co/blog/mlabonne/decoding-strategies) · [HF Tokenizers](https://huggingface.co/learn/llm-course/en/chapter2/4) · [CS236 Generative Models](https://deepgenerativemodels.github.io/notes/introduction/)
- **长上下文与 Hybrid Attention**：[RULER Benchmark](https://arxiv.org/abs/2404.06654) · [OOLONG (arXiv:2511.02817)](https://arxiv.org/abs/2511.02817) · [Kimi K3](https://arxiv.org/abs/2607.24653)
- **训练与 RLVR**：[DCLM](https://arxiv.org/abs/2406.11794) · [The Finetuner's Fallacy](https://arxiv.org/abs/2603.16177) · [DeepSeekMath / GRPO](https://arxiv.org/abs/2402.03300) · [SWE-smith](https://arxiv.org/abs/2504.21798)
- **推理与 Scaling**：[HF Prefill/Decode](https://huggingface.co/blog/tngtech/llm-performance-prefill-decode-concurrent-requests) · [Speculative Sampling](https://arxiv.org/abs/2302.01318) · [Controlling Reasoning Effort (Raschka)](https://magazine.sebastianraschka.com/p/controlling-reasoning-effort-in-llms) · [Large Language Monkeys](https://arxiv.org/abs/2407.21787) · [Self-Consistency](https://arxiv.org/abs/2203.11171)
- **Structured I/O &amp; RLM**：[SGLang FSM 约束解码](https://arxiv.org/abs/2312.07104) · [DSPy Docs](https://dspy.ai/current/) · [Recursive Language Models (RLMs)](https://arxiv.org/abs/2512.24601) · [Alex Zhang RLM Blog](https://alexzhang13.github.io/blog/2025/rlm/)

</details>

### 🏁 L02 通关验收 Checklist

- [ ] **看课**：看完 Lecture 02 视频并通读 176 页 `lecture02.pdf`
- [ ] **精读**：读完 Anthropic Context Engineering、Linear Attention 核心推导与 Transformer 复杂度对比
- [ ] **实测**：完成 1 个轻量微实验（Temperature 稳定性 或 KV Cache 前缀命中对比）
- [ ] **输出**：完成 `cs329z/L02/L02_NOTES.md`（6 道闭卷题 + 4 场景故障诊断表 + 微实验记录）
