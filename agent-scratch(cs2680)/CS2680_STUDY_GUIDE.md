# Harvard CS2680 自学指南：Modern AI Systems (Agents & System Optimizations)

> 课程定位：哈佛大学 SEAS 研究生系统课程（授课教师：Juncheng Yang，Harvard MaDSys Lab）。  
> 核心主线：**从上层 Agent 应用与 Harness 出发，逐层剥开黑盒，直到底层 LLM Serving 推理引擎与全栈协同优化**。

---

## 官方入口与总览

- **课程官网**：[cs2680.seas.harvard.edu](https://cs2680.seas.harvard.edu/) / [cs2680.com](https://cs2680.com)
- **官方阅读清单（按周/日期）**：[Readings by Date](https://cs2680.seas.harvard.edu/readings/)
- **实验室与课程公开仓库**：[Harvard MaDSys Lab GitHub](https://github.com/HarvardMadSys)
- **课程形式**：共分 **Part I（LLMs & Agents）** 与 **Part II（Systems for LLMs & Agents）** 两大模块，**无期中/期末考试、无官方录播**，核心评估为 5 个递进式作业（占 70%）+ Final Project（20%）+ 课堂参与（10%）。

### 全程进度总览（Mads 五连栈）

| 阶段 | 对应模块 / 作业 | 权重 | 核心目标 | 建议周期 |
| :--- | :--- | :---: | :--- | :---: |
| **阶段 0** | 先修基础（Prerequisites） | — | 补齐 OS/系统、PyTorch 与 LLM 基础概念 | 1 周（按需） |
| **阶段 1** | **A1 `Mads-Lens`**（Part I） | 10% | 给 Claude Code 造观测前端，透视 Agent 真实轨迹 | 1～2 周 |
| **阶段 2** | **A2 `Mads-Loop`**（Part I） | 10% | 从零手写 Agent Loop，并搭建可量化评测集（Eval） | 2 周 |
| **阶段 3** | **A3 `Mads-Opt`**（Part I） | 20% | 围绕黑盒模型 API 做极致 Token / 成本 / 准确率优化 | 2～3 周 |
| **阶段 4** | **A4 `Mads-Serve`**（Part II） | 20% | 部署并掌控开源 LLM 推理引擎，替换商业 API | 2～3 周 |
| **阶段 5** | **A5 `Mads-Stack` + Final Project** | 30% | 打通 Agent Harness 与 Serving 引擎做全栈联合优化 | 2～3 周 |

---

## 阶段 0：先修准备（Prerequisites）

### 学习大纲
1. 计算机系统核心直觉：虚拟内存、分页（Paging）、缓存局部性、进程/线程与并发调度。
2. 机器学习与深度学习基础：Transformer 前向传播、Attention 计算、PyTorch 张量与 GPU 基础。
3. 工程工具链：Linux Shell、Git、Python 异步编程（`asyncio`）、HTTP / SSE / WebSocket。

### 核心学习内容
- 理解为什么 OS 的“虚拟内存分页”思想会被直接迁移到 LLM 的 `PagedAttention` 中。
- 熟悉计算密集型（Compute-bound）与访存密集型（Memory-bandwidth-bound）的基本区别。
- 熟练使用 Python + PyTorch 跑通基础模型推理，并能在命令行高效调试进程与网络。

### 在线学习资料（官方推荐预备读物）
- **操作系统**：[Operating Systems: Three Easy Pieces (OSTEP)](https://pages.cs.wisc.edu/~remzi/OSTEP/)（重点看 Virtualization / Memory Paging 与 Concurrency 章节）
- **AI 系统**：[Machine Learning Systems (`mlsysbook.ai`)](https://mlsysbook.ai)
- **LLM 基础**：[Foundations of Large Language Models (arXiv:2501.09223)](https://arxiv.org/abs/2501.09223)
- **深度学习速通**：[The Little Book of Deep Learning (François Fleuret, PDF)](https://fleuret.org/public/lbdl.pdf) | [官方主页](https://fleuret.org/francois/lbdl.html)

---

## 阶段 1：A1 `Mads-Lens` — 观察 Agent 工作（Part I 前半）

### 学习大纲
1. 现代 Coding Agent 的工作模式与无头（Headless）编程接口。
2. 流式事件协议（NDJSON / `stream-json`）解析与事件生命周期。
3. 实时可观测性架构：子进程管理 → SSE / WebSocket 推送 → 前端轨迹渲染。
4. Subagent 树状执行可视化、多轮会话续接（`--resume`）与成本监控。

### 核心学习内容
- **摸透 CLI 事件流**：
  ```bash
  claude -p "你的任务提示词" --output-format stream-json --verbose
  ```
  重点拆解四类事件：`system/init`（`session_id`、工具清单）、`assistant`（思考/文本与 `tool_use`）、`user`（`tool_result` 与错误回传）、`result`（总耗时、Token 明细、Cache 命中、费用）。
- **多轮会话续接**：解析并保存 `session_id`，通过 `--resume <session_id>` 在同一上下文内继续追问。
- **后端桥接层**：用 Python FastAPI 或 Node.js 启动子进程，实时读取 `stdout` / `stderr`，通过 SSE/WebSocket 推送前端，同时将原始 `.jsonl` 轨迹持久化落盘。
- **前端可视化设计**：
  - 实时展示运行状态、支持选择工作目录（`cwd`）与报错/中止展示。
  - 将 `tool_use` 与 `tool_result` 按 ID 配对展示，支持长输出折叠与代码高亮。
  - **Subagent 分叉视图**：将子代理事件嵌套在派生调用下，支持折叠与大纲导航。
  - 实时统计单轮与累计的 Input / Output / Cache Token 及费用。

### 实战产出与验收清单
- [ ] `assignment1/`：可运行的本地 Web UI + 后端服务代码。
- [ ] 原始 `.jsonl` 会话归档与回放能力。
- [ ] `assignment1/writeup.md`：包含架构说明、UI 截图、额外特性，以及**实测观察笔记**（记录 Token 主要花在哪、Cache 命中率如何、Agent 何时会卡壳）。

### 在线学习资料
- **课程主线**：[CS2680 Readings by Date](https://cs2680.seas.harvard.edu/readings/)
- **Claude Code 无头模式与 `stream-json` 文档**：[Run Claude Code Programmatically](https://code.claude.com/docs/en/headless)
- **Agent 架构最佳实践**：[Anthropic Research: Building Effective Agents](https://www.anthropic.com/research/building-effective-agents)
- **工具协议标准**：[Model Context Protocol (MCP) 官方文档](https://modelcontextprotocol.io/)

---

## 阶段 2：A2 `Mads-Loop` — 自建 Agent 运行时与评测集（Part I 中段）

### 学习大纲
1. Agent Loop（Harness）核心设计：Prompt 组装 → LLM 调用 → Tool 解析与执行 → 状态回填 → 终止条件。
2. 工具系统设计（Tool Design）：文件读写、代码搜索、Shell 执行、错误处理与安全沙箱。
3. 上下文与状态管理（Context & Memory）：消息历史维护、截断策略、失败恢复。
4. 评测体系（Evaluation）：构建自动化、可复现的 Eval Set 与评分器（Grader）。

### 核心学习内容
- **脱离黑盒 CLI，手写极简 Harness**：直接对接大模型 API（如 Anthropic / OpenAI / 兼容接口），用纯 Python 实现完整的 ReAct / Tool-Use 循环。
- **工具工程细节**：设计清晰的 Tool Schema、处理非法 JSON 参数、限制超长命令行输出、设置超时与最大步数（Max Steps）防止死循环。
- **构建专属 Eval Set（决定后续 A3–A5 成败）**：
  - 准备一批覆盖不同难度的真实任务（如修 Bug、补单测、小型重构），每个任务配有确定性的自动验证脚本（如 `pytest`）。
  - 统一记录核心基线指标：**Pass Rate（成功率）**、**Total Tokens**、**API Cost（费用）**、**Wall-clock Latency（端到端耗时）**、**Steps（步数）**。

### 实战产出与验收清单
- [ ] `assignment2/`：自研 Agent Loop 实现（可无缝接入 A1 的日志格式/可视化界面）。
- [ ] 自动化 Eval 评测脚本与基线成绩单（Baseline Benchmark）。
- [ ] 对比报告：自研 Loop 与 Claude Code 在同一批任务上的轨迹差异分析。

### 在线学习资料
- **经典范式论文**：[ReAct: Synergizing Reasoning and Acting in Language Models (arXiv:2210.03629)](https://arxiv.org/abs/2210.03629)
- **软件工程 Agent 评测基准**：[SWE-bench: Can Language Models Resolve Real-World GitHub Issues? (arXiv:2310.06770)](https://arxiv.org/abs/2310.06770)
- **Agent 模式与评测思路**：[Building Effective Agents (Anthropic)](https://www.anthropic.com/research/building-effective-agents)
- **工具标准参考**：[Model Context Protocol (MCP)](https://modelcontextprotocol.io/)

---

## 阶段 3：A3 `Mads-Opt` — 黑盒 API 极致优化（Part I 后半）

### 学习大纲
1. Token 经济学与瓶颈剖析：把每一轮请求拆解到 System / Tools / History / Output。
2. Context Engineering（上下文工程）：前缀稳定性与 Prompt Caching 命中率最大化。
3. 信息压缩与检索：工具输出裁剪、历史轨迹摘要（Compaction）、按需加载工具与文件。
4. 高级策略：多智能体分工（Subagent 隔离上下文）、大小模型路由（Model Routing）、并行工具调用与提前终止。

### 核心学习内容
- **Profiling 先行**：用 A1 的观测工具和 A2 的 Eval，画出一轮任务的 Token 消耗瀑布图，找出“最贵的 20% 步骤”。
- **Prompt Caching 优化**：保持 System Prompt、Tool 定义和历史前缀严格稳定，避免把动态时间戳或易变状态放在前缀中导致缓存击穿。
- **上下文瘦身**：
  - 限制 `grep` / `cat` / `bash` 返回的冗余噪声；用行号范围读取替代整文件读取。
  - 当上下文接近阈值时执行结构化摘要（保留关键文件路径、已验证结论、当前计划）。
- **Routing 与并发**：简单检索/总结路由给便宜快模型，复杂推理留给旗舰模型；互不依赖的只读工具调用并发执行。
- **严格 A/B 实验**：每次只改一个优化项，在 A2 的 Eval 上跑出 **Accuracy vs. Cost / Latency** 的 Pareto 前沿曲线。

### 实战产出与验收清单
- [ ] `assignment3/`：优化后的 Agent Harness 代码与实验配置。
- [ ] 完整消融实验数据表（Baseline → 各优化项叠加效果）。
- [ ] **技术博客 / 报告**（课程核心要求之一）：展示从 Profiling 发现问题、提出假设到量化验证的完整工程闭环。

### 在线学习资料
- **课程对应阅读**：[CS2680 Readings by Date](https://cs2680.seas.harvard.edu/readings/)（Agent Design / Context Management / Cost-Effective Optimization 部分）
- **核心工程方法论**：[Building Effective Agents (Anthropic)](https://www.anthropic.com/research/building-effective-agents)
- **实操参考**：各主流模型厂商官方文档中的 **Prompt Caching**、**Tool Use / Parallel Tool Calling** 与 **Structured Outputs** 章节。

---

## 阶段 4：A4 `Mads-Serve` — 掌控底层 LLM Serving 引擎（Part II 前半）

### 学习大纲
1. LLM 推理硬件视角：GPU 架构、Arithmetic Intensity 与 Roofline 模型。
2. 推理两阶段特性：**Prefill（计算密集）** vs. **Decode（访存带宽密集）**。
3. 批处理与调度：Static Batching → Continuous Batching（Iteration-level Scheduling）→ Chunked Prefill。
4. 显存与算子优化：KV-Cache 显存计算、PagedAttention、FlashAttention。
5. 推理加速技术：权重量化（INT8 / INT4 / FP8）与投机解码（Speculative Decoding）。

### 核心学习内容
- **手算显存与性能上限**：根据模型参数量、层数、Head 数、GQA 配置和上下文长度，手算单个请求的 KV-Cache 显存占用与 GPU 理论带宽上限。
- **部署并接管开源 Serving 引擎**：在云端/本地 GPU 上使用 **vLLM** 或 **SGLang** 部署开源模型（如 Qwen / DeepSeek / Llama 系列），替换 A2/A3 中的商业黑盒 API。
- **压测与核心指标观测**：
  - 区分并测量 **TTFT（Time To First Token）**、**TPOT / ITL（Time Per Output Token）** 与 **Throughput（tokens/s）**。
  - 对比不同 `max-num-seqs`、`max-num-batched-tokens`、Chunked Prefill、量化精度（BF16 vs. AWQ/FP8）对延迟与吞吐的影响。
- **深入源码与机制**：阅读 vLLM / SGLang 的调度器与 KV-Cache 分配器核心逻辑，理解内存碎片如何被 PagedAttention 消除。

### 实战产出与验收清单
- [ ] `assignment4/`：自部署 Serving 配置、Benchmark 压测脚本、与 A2/A3 Agent 对接的适配层。
- [ ] 性能分析报告：不同并发度、序列长度、量化/批处理配置下的 TTFT / TPOT / Throughput 实测曲线。

### 在线学习资料
- **KV-Cache 分页管理（vLLM）**：[Efficient Memory Management for Large Language Model Serving with PagedAttention (arXiv:2309.06180)](https://arxiv.org/abs/2309.06180)
- **Chunked Prefill 与无卡顿调度（Sarathi-Serve）**：[Taming Throughput-Latency Tradeoff in LLM Inference with Sarathi-Serve (arXiv:2403.02310)](https://arxiv.org/abs/2403.02310)
- **IO 感知注意力算子**：[FlashAttention: Fast and Memory-Efficient Exact Attention with IO-Awareness (arXiv:2205.14135)](https://arxiv.org/abs/2205.14135)
- **权重量化**：[AWQ: Activation-aware Weight Quantization (arXiv:2306.00978)](https://arxiv.org/abs/2306.00978)
- **投机解码**：[Fast Inference from Transformers via Speculative Decoding (arXiv:2211.17192)](https://arxiv.org/abs/2211.17192)
- **开源推理框架文档**：[vLLM GitHub](https://github.com/vllm-project/vllm) | [SGLang GitHub](https://github.com/sgl-project/sglang)

---

## 阶段 5：A5 `Mads-Stack` & Final Project — 全栈联合优化（Part II 后半）

### 学习大纲
1. Agentic Workload 的独特系统特征：长共享前缀、多轮突发请求、工具等待空窗（Tool-call Stall）、树状 Subagent 并发。
2. 前缀复用与缓存感知调度：RadixAttention / Automatic Prefix Caching、Cache-aware Routing。
3. 分布式推理架构：Prefill-Decode 分离（PD Disaggregation）、多实例负载均衡。
4. 全栈协同设计（Co-design）：让上层 Agent Harness 与底层 Serving 引擎互相感知、联合优化。

### 核心学习内容
- **Prefix Caching 实战**：在多轮 Agent 对话与多 Subagent 分支场景下，开启并实测 Prefix Caching（如 SGLang 的 RadixAttention 或 vLLM 的 APC）对 TTFT 的加速效果。
- **跨层协同优化思路**：
  - 上层 Agent 主动对齐 Prompt 前缀结构，配合底层前缀树最大化缓存命中。
  - 利用工具执行的空窗期管理 KV-Cache 生命周期（换出/保留策略），避免长工具调用占满显存或导致昂贵的重新 Prefill。
  - 结合任务优先级与剩余步数做 Agent-aware 调度，或在多副本部署下做基于前缀亲和性（Prefix-affinity）的路由。
- **Final Project（综合大作业）**：围绕一个具体的 Agent 系统瓶颈（如多智能体并发吞吐、长上下文 KV-Cache 卸载、投机执行工具调用等），完成原型实现、系统评测与 Demo 展示。

### 实战产出与验收清单
- [ ] `assignment5/`：全栈优化后的端到端 Agent + Serving 系统代码。
- [ ] **全栈优化技术博客**（课程核心要求）：对比“纯上层优化（A3）”与“全栈协同优化（A5）”的端到端延迟、吞吐与成本收益。
- [ ] `final_project/`：自选课题的完整代码、评测实验与演示 Demo。

### 在线学习资料
- **前缀复用与结构化生成（SGLang / RadixAttention）**：[SGLang: Efficient Execution of Structured Language Model Programs (arXiv:2312.07104)](https://arxiv.org/abs/2312.07104)
- **Prefill-Decode 分离架构（DistServe）**：[DistServe: Disaggregating Prefill and Decoding for Goodput-optimized Large Language Model Serving (arXiv:2401.09670)](https://arxiv.org/abs/2401.09670)
- **课程最新阅读列表**：[CS2680 Readings by Date](https://cs2680.seas.harvard.edu/readings/)（Routing / Load Balancing / Agentic Systems 部分）

---

## 推荐本地仓库结构

建议在当前 `agent-scratch(cs2680)` 目录中直接按课程结构组织代码与笔记：

```text
agent-scratch(cs2680)/
├── CS2680_STUDY_GUIDE.md   # 本学习指南
├── notes/                  # 论文阅读笔记与实验记录
├── assignment1/            # Mads-Lens: Coding Agent 观测前端 + writeup.md
├── assignment2/            # Mads-Loop: 自研 Agent Loop + Eval 评测集
├── assignment3/            # Mads-Opt:  黑盒 API / Harness 优化 + 技术博客
├── assignment4/            # Mads-Serve: 开源模型 Serving 部署与压测
├── assignment5/            # Mads-Stack: 全栈协同优化 + 技术博客
└── final_project/          # 综合项目与 Demo
```
