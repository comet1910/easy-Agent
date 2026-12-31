#!/usr/bin/env python3
"""
Build clean, self-contained, interactive HTML study guides from CS329Z Markdown files.
Zero external Python dependencies (Python 3.9+ stdlib only).
Works seamlessly over file:// (double-click to open) as well as HTTP.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent

PAGES = [
    {
        "id": "overview",
        "nav_label": "课程总览",
        "nav_sub": "10 大模块 · 8 阶段路线",
        "badge": "COURSE OVERVIEW",
        "short_num": "总览",
        "src": ROOT / "CS329Z_STUDY_GUIDE.md",
        "out": ROOT / "index.html",
        "rel_root": "",
        "hero_title": "Stanford CS329Z：Engineering AI Agents",
        "hero_desc": "从单一语言模型迈向复合 AI 系统与自主智能体 — 完整课程拆解、19 讲大纲与 8 阶段自学路线图",
        "hero_actions": [
            ("课程官网", "https://cs329z.stanford.edu/", "primary"),
            ("HW1 Harness 仓库", "https://github.com/cs329z/assignment1-harness", "ghost"),
            ("HW2 Evals 仓库", "https://github.com/cs329z/assignment2-harness", "ghost"),
        ],
    },
    {
        "id": "l01",
        "nav_label": "L01 · Intro to Agents",
        "nav_sub": "架构解剖与五大挑战",
        "badge": "THEME 1 · WEEK 1",
        "short_num": "01",
        "src": ROOT / "L01" / "L01_STUDY_GUIDE.md",
        "out": ROOT / "L01" / "L01_STUDY_GUIDE.html",
        "rel_root": "../",
        "hero_title": "L01 · Introduction — What Are Agentic Systems?",
        "hero_desc": "建立「System + Data + Evals」三层工程观，厘清 Workflow vs. Agent 边界与五大核心组件",
        "hero_actions": [
            ("观看 Lecture 01 视频", "https://youtu.be/DGI4vucR71w", "primary"),
            ("官方讲义 PDF (71页)", "https://web.stanford.edu/class/cs329z/slides/lecture01.pdf", "ghost"),
        ],
        "kpis": [
            ("建议耗时", "3 – 5 小时"),
            ("官方讲义", "71 页 Slides"),
            ("官方必读", "3 篇文献"),
            ("核心产出", "L01_NOTES.md"),
        ],
        "takeaways": [
            ("KEY 01 · 架构边界", "Workflow vs. Agent", "本质区别只看谁决定下一步：代码固定步骤 = Workflow，LLM 动态决策 = Agent。"),
            ("KEY 02 · 五大组件", "ReAct 闭环解剖", "LLM Core + Planning + Memory(三类) + Tools(4步) + Environment 构成完整循环。"),
            ("KEY 03 · 工程红线", "帕累托成本 & 安全", "拒绝只刷准确率（简单基线常以 1/50 成本打平复杂 SOTA），且任务完成 ≠ 安全合规。"),
        ],
        "steps": [
            ("Step 1 · 1.5h", "带 5 问题看课", "视频 + 71 页 Slides"),
            ("Step 2 · 1.5h", "精读 3 篇文献", "重点啃 Kapoor 2025"),
            ("Step 3 · 0.5h", "真实代码映射", "拆解 claude-200line"),
            ("Step 4 · 0.5h", "闭卷输出验收", "6 题 + 选型 + 项目种子"),
        ],
    },
    {
        "id": "l02",
        "nav_label": "L02 · LLMs for Builders",
        "nav_sub": "架构、KV Cache 与上下文工程",
        "badge": "THEME 1 · WEEK 2",
        "short_num": "02",
        "src": ROOT / "L02" / "L02_STUDY_GUIDE.md",
        "out": ROOT / "L02" / "L02_STUDY_GUIDE.html",
        "rel_root": "../",
        "hero_title": "L02 · LLMs for Builders",
        "hero_desc": "从 Builder 视角吃透 Attention、RLVR、Prefill/Decode、Test-Time Scaling 与 Context Engineering 铁律",
        "hero_actions": [
            ("观看 Lecture 02 视频", "https://youtu.be/Vr1NzH8bT44", "primary"),
            ("官方讲义 PDF (176页)", "https://web.stanford.edu/class/cs329z/slides/lecture02.pdf", "ghost"),
        ],
        "kpis": [
            ("建议耗时", "4 – 6 小时"),
            ("官方讲义", "176 页 Slides"),
            ("官方必读", "3 篇文献"),
            ("核心产出", "笔记 + 缓存微实验"),
        ],
        "takeaways": [
            ("KEY 01 · 保缓存铁律", "绝不乱改历史前缀", "改写 System Prompt 或历史消息会改变位置编码，导致整段 KV Cache 与缓存折扣瞬间作废。"),
            ("KEY 02 · 训练与缩放", "RLVR & Test-Time Scaling", "RLHF 易诱发奉承；RLVR 靠可验证奖励爆发。有校验器多采样，无校验器多数投票。"),
            ("KEY 03 · 上下文工程", "对抗 Context Rot", "注意力是有限预算：精简工具、按需检索，并用 Compaction / Sub-agent 隔离长程噪声。"),
        ],
        "steps": [
            ("Step 1 · 2.0h", "带 5 问题看课", "视频 + 176 页动画 Slides"),
            ("Step 2 · 1.5h", "精读 3 篇文献", "重点 Anthropic 上下文指南"),
            ("Step 3 · 0.5h", "动手跑微实验", "测 Temp 或前缀缓存命中"),
            ("Step 4 · 0.5h", "闭卷输出验收", "6 题 + 4 故障诊断表"),
        ],
    },
    {
        "id": "l03",
        "nav_label": "L03 · RAG + Agents",
        "nav_sub": "BM25、ColBERT 与 9 大失效",
        "badge": "THEME 2 · WEEK 2",
        "short_num": "03",
        "src": ROOT / "L03" / "L03_STUDY_GUIDE.md",
        "out": ROOT / "L03" / "L03_STUDY_GUIDE.html",
        "rel_root": "../",
        "hero_title": "L03 · Retrieval-Augmented Generation (RAG)",
        "hero_desc": "掌握索引切块、BM25/DPR/RRF/ColBERT、Agentic RAG 闭环与 9 大排错清单，直通 HW1 Part 1",
        "hero_actions": [
            ("观看 Lecture 03 视频", "https://youtu.be/psLc-46GqY0", "primary"),
            ("官方讲义 PDF (63页)", "https://web.stanford.edu/class/cs329z/slides/lecture03.pdf", "ghost"),
        ],
        "kpis": [
            ("建议耗时", "4 – 6 小时"),
            ("官方讲义", "63 页 Slides"),
            ("官方必读", "3 篇奠基论文"),
            ("核心产出", "笔记 + mini_bm25_rrf.py"),
        ],
        "takeaways": [
            ("KEY 01 · 索引不失忆", "Contextual & Late Chunking", "孤块切分易丢上下文；结合全文补前缀或长窗编码池化，跨段汇总用 RAPTOR + HNSW。"),
            ("KEY 02 · 混合与精排", "BM25 + DPR → RRF → 精排", "字面与语义互补、用 RRF 排名融合，直通 HW1 Part 1 纯 Python 手写 BM25。"),
            ("KEY 03 · 9 大排错", "三层定位 & 严防安全事故", "按 Retrieval / Reader / Loop 三层排错，警惕权限泄露与检索提示注入两大红线。"),
        ],
        "steps": [
            ("Step 1 · 1.5h", "带 5 问题看课", "视频 + 63 页(含立项指导)"),
            ("Step 2 · 1.5h", "精读 3 篇论文", "RAG / DPR / ColBERT 核心"),
            ("Step 3 · 1.0h", "40 行代码热身", "手写 BM25 + RRF + 指标"),
            ("Step 4 · 0.5h", "闭卷与锁定项目", "6 题 + 排错 + 确认数据源"),
        ],
    },
]


# Bespoke, crisp, theme-aware inline SVGs (work 100% offline + Retina + Dark Mode)
DIAGRAMS: Dict[str, str] = {
    "overview": """
<figure class="diagram-card">
  <div class="diagram-header">
    <span class="diagram-tag">LEARNING ROADMAP</span>
    <span class="diagram-title">CS329Z 全程学习主线（10–12 周 · 两大硬核作业 + 综合大项目）</span>
  </div>
  <svg viewBox="0 0 860 220" class="diagram-svg" role="img" aria-label="CS329Z 全程学习主线">
    <defs>
      <marker id="arr-ov" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto">
        <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--accent)"/>
      </marker>
    </defs>

    <!-- Row 1: Steps 1 -> 2 -> 3 -->
    <rect x="18" y="18" width="244" height="74" rx="14" class="svg-box-subtle"/>
    <text x="36" y="42" class="svg-kicker">STEP 1 · WEEK 1–2</text>
    <text x="36" y="64" class="svg-title-sm">认知与 LLM 底座（L01–L02）</text>
    <text x="36" y="81" class="svg-sub">三层工程观 · KV Cache · 上下文工程</text>

    <path d="M 262 55 L 300 55" class="svg-line-accent" marker-end="url(#arr-ov)"/>

    <rect x="308" y="18" width="244" height="74" rx="14" class="svg-box-primary"/>
    <text x="326" y="42" class="svg-kicker-accent">STEP 2 · 硬核实战 HW1 ★</text>
    <text x="326" y="64" class="svg-title-sm">无框架手写 Harness（L03–L04）</text>
    <text x="326" y="81" class="svg-sub">RAG / BM25 / MCP / 沙箱 / 记忆 / HITL</text>

    <path d="M 552 55 L 590 55" class="svg-line-accent" marker-end="url(#arr-ov)"/>

    <rect x="598" y="18" width="244" height="74" rx="14" class="svg-box-card"/>
    <text x="616" y="42" class="svg-kicker">STEP 3 · WEEK 3–5</text>
    <text x="616" y="64" class="svg-title-sm">框架、记忆与多智能体（L05–L08）</text>
    <text x="616" y="81" class="svg-sub">DSPy · LangGraph · MemGPT · A2A</text>

    <!-- Connector Row 1 -> Row 2 -->
    <path d="M 720 92 L 720 122" class="svg-line-accent" marker-end="url(#arr-ov)"/>

    <!-- Row 2: Steps 6 <- 5 <- 4 (snake flow for zero visual clutter) -->
    <rect x="598" y="130" width="244" height="74" rx="14" class="svg-box-card"/>
    <text x="616" y="154" class="svg-kicker">STEP 4 · WEEK 5–7</text>
    <text x="616" y="176" class="svg-title-sm">优化与数据飞轮（L09, L11–L12）</text>
    <text x="616" y="193" class="svg-sub">GEPA / GRPO · 合成数据 · SWE-smith</text>

    <path d="M 598 167 L 560 167" class="svg-line-accent" marker-end="url(#arr-ov)"/>

    <rect x="308" y="130" width="244" height="74" rx="14" class="svg-box-primary"/>
    <text x="326" y="154" class="svg-kicker-accent">STEP 5 · 硬核实战 HW2 ★</text>
    <text x="326" y="176" class="svg-title-sm">严谨评测体系（L10, L13–L16）</text>
    <text x="326" y="193" class="svg-sub">4 元组框架 · Harbor · LLM-as-Judge</text>

    <path d="M 308 167 L 270 167" class="svg-line-accent" marker-end="url(#arr-ov)"/>

    <rect x="18" y="130" width="244" height="74" rx="14" class="svg-box-subtle"/>
    <text x="36" y="154" class="svg-kicker">STEP 6 · 终局交付</text>
    <text x="36" y="176" class="svg-title-sm">安全、前沿与 Project（L17–L19）</text>
    <text x="36" y="193" class="svg-sub">红队防御 · Coding/Proactive · 论文级项目</text>
  </svg>
</figure>
""",
    "l01": """
<figure class="diagram-card">
  <div class="diagram-header">
    <span class="diagram-tag">ARCHITECTURE DIAGRAM</span>
    <span class="diagram-title">Agent 五大核心组件与 ReAct 循环映射</span>
  </div>
  <svg viewBox="0 0 860 300" class="diagram-svg" role="img" aria-label="Agent 五大核心组件与 ReAct 循环映射">
    <defs>
      <marker id="arr-accent" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
        <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--accent)"/>
      </marker>
      <marker id="arr-muted" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
        <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--text-muted)"/>
      </marker>
    </defs>

    <!-- Environment -->
    <rect x="24" y="102" width="186" height="96" rx="14" class="svg-box-subtle"/>
    <text x="117" y="132" text-anchor="middle" class="svg-kicker">ENVIRONMENT</text>
    <text x="117" y="156" text-anchor="middle" class="svg-title">外部世界</text>
    <text x="117" y="178" text-anchor="middle" class="svg-sub">OS · 终端 · 浏览器 · 数据库</text>

    <!-- LLM Core -->
    <rect x="300" y="90" width="256" height="120" rx="16" class="svg-box-primary"/>
    <text x="428" y="120" text-anchor="middle" class="svg-kicker-accent">LLM CORE + REASONING</text>
    <text x="428" y="146" text-anchor="middle" class="svg-title">推理与规划核心</text>
    <text x="428" y="168" text-anchor="middle" class="svg-sub">Think[...] 更新内部状态</text>
    <text x="428" y="188" text-anchor="middle" class="svg-sub">ReAct · Reflexion · Debate</text>

    <!-- Memory -->
    <rect x="300" y="12" width="256" height="54" rx="12" class="svg-box-card"/>
    <text x="428" y="34" text-anchor="middle" class="svg-kicker">MEMORY · 记忆层</text>
    <text x="428" y="53" text-anchor="middle" class="svg-sub">Episodic · Semantic · Procedural</text>

    <!-- Tools -->
    <rect x="646" y="102" width="190" height="96" rx="14" class="svg-box-card"/>
    <text x="741" y="130" text-anchor="middle" class="svg-kicker">TOOLS · 工具层</text>
    <text x="741" y="154" text-anchor="middle" class="svg-title">4 步工具调用</text>
    <text x="741" y="176" text-anchor="middle" class="svg-sub">Select → Args → Validate → Exec</text>

    <!-- Env -> Core -->
    <path d="M 210 150 L 292 150" class="svg-line-accent" marker-end="url(#arr-accent)"/>
    <rect x="218" y="126" width="66" height="20" rx="6" class="svg-pill"/>
    <text x="251" y="140" text-anchor="middle" class="svg-pill-text">Obs 观察</text>

    <!-- Core -> Tools -->
    <path d="M 556 150 L 638 150" class="svg-line-accent" marker-end="url(#arr-accent)"/>
    <rect x="564" y="126" width="66" height="20" rx="6" class="svg-pill"/>
    <text x="597" y="140" text-anchor="middle" class="svg-pill-text">Act 动作</text>

    <!-- Core <-> Memory -->
    <path d="M 404 90 L 404 72" class="svg-line-muted" marker-end="url(#arr-muted)"/>
    <path d="M 452 66 L 452 84" class="svg-line-muted" marker-end="url(#arr-muted)"/>
    <text x="364" y="82" text-anchor="end" class="svg-edge-label">Write</text>
    <text x="492" y="82" text-anchor="start" class="svg-edge-label">Read</text>

    <!-- Tools -> Env feedback loop -->
    <path d="M 741 198 L 741 258 Q 741 274 725 274 L 133 274 Q 117 274 117 258 L 117 206" class="svg-line-dashed" marker-end="url(#arr-accent)"/>
    <rect x="330" y="261" width="196" height="24" rx="12" class="svg-pill"/>
    <text x="428" y="277" text-anchor="middle" class="svg-pill-text">沙箱执行工具 → 改变环境状态</text>
  </svg>
</figure>
""",
    "l02": """
<figure class="diagram-card">
  <div class="diagram-header">
    <span class="diagram-tag">SYSTEM CAUSALITY</span>
    <span class="diagram-title">LLM 底层物理机制 → Agent 工程设计约束</span>
  </div>
  <svg viewBox="0 0 860 320" class="diagram-svg" role="img" aria-label="LLM 底层物理机制如何约束 Agent 工程设计">
    <defs>
      <marker id="arr-l02" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--accent)"/>
      </marker>
    </defs>

    <!-- Row 1 -->
    <rect x="20" y="16" width="290" height="60" rx="12" class="svg-box-subtle"/>
    <text x="36" y="40" class="svg-title-sm">架构与位置编码</text>
    <text x="36" y="60" class="svg-sub">Softmax O(n²) vs. Linear O(n) · 有限注意力预算</text>
    <path d="M 310 46 L 456 46" class="svg-line-accent" marker-end="url(#arr-l02)"/>
    <rect x="328" y="28" width="112" height="20" rx="6" class="svg-pill"/>
    <text x="384" y="42" text-anchor="middle" class="svg-pill-text">决定长文召回</text>
    <rect x="466" y="16" width="374" height="60" rx="12" class="svg-box-primary"/>
    <text x="484" y="40" class="svg-title-sm">Context Engineering 上下文工程</text>
    <text x="484" y="60" class="svg-sub">对抗 Context Rot · 精简工具 · 按需检索与 Compaction</text>

    <!-- Row 2 -->
    <rect x="20" y="92" width="290" height="60" rx="12" class="svg-box-subtle"/>
    <text x="36" y="116" class="svg-title-sm">Prefill / Decode 与 KV Cache</text>
    <text x="36" y="136" class="svg-sub">Prefill 算力瓶颈 · Decode 显存带宽瓶颈</text>
    <path d="M 310 122 L 456 122" class="svg-line-accent" marker-end="url(#arr-l02)"/>
    <rect x="328" y="104" width="112" height="20" rx="6" class="svg-pill"/>
    <text x="384" y="118" text-anchor="middle" class="svg-pill-text">改前缀即失效</text>
    <rect x="466" y="92" width="374" height="60" rx="12" class="svg-box-card"/>
    <text x="484" y="116" class="svg-title-sm">顺序追加保缓存（Append Sequentially）</text>
    <text x="484" y="136" class="svg-sub">保持 System Prompt / 工具 / 历史前缀字节级稳定</text>

    <!-- Row 3 -->
    <rect x="20" y="168" width="290" height="60" rx="12" class="svg-box-subtle"/>
    <text x="36" y="192" class="svg-title-sm">后训练：SFT → RLHF → RLVR</text>
    <text x="36" y="212" class="svg-sub">可验证奖励（单测 / 证明 / 精确匹配）</text>
    <path d="M 310 198 L 456 198" class="svg-line-accent" marker-end="url(#arr-l02)"/>
    <rect x="328" y="180" width="112" height="20" rx="6" class="svg-pill"/>
    <text x="384" y="194" text-anchor="middle" class="svg-pill-text">算力换准确率</text>
    <rect x="466" y="168" width="374" height="60" rx="12" class="svg-box-card"/>
    <text x="484" y="192" class="svg-title-sm">Test-Time Scaling 推理扩展</text>
    <text x="484" y="212" class="svg-sub">可控 Reasoning Effort · Repeated Sampling · 多数投票</text>

    <!-- Row 4 -->
    <rect x="20" y="244" width="290" height="60" rx="12" class="svg-box-subtle"/>
    <text x="36" y="268" class="svg-title-sm">自回归采样与 Logits 掩码</text>
    <text x="36" y="288" class="svg-sub">Temp / Top-p / Top-k 决定输出熵与稳定性</text>
    <path d="M 310 274 L 456 274" class="svg-line-accent" marker-end="url(#arr-l02)"/>
    <rect x="328" y="256" width="112" height="20" rx="6" class="svg-pill"/>
    <text x="384" y="270" text-anchor="middle" class="svg-pill-text">组件通信契约</text>
    <rect x="466" y="244" width="374" height="60" rx="12" class="svg-box-card"/>
    <text x="484" y="268" class="svg-title-sm">Structured I/O 结构化契约</text>
    <text x="484" y="288" class="svg-sub">FSM 约束解码（SGLang）· DSPy Signatures · 轻量分类器</text>
  </svg>
</figure>
""",
    "l03": """
<figure class="diagram-card">
  <div class="diagram-header">
    <span class="diagram-tag">END-TO-END PIPELINE</span>
    <span class="diagram-title">从静态 RAG 管线演进到 Agentic RAG 闭环</span>
  </div>
  <svg viewBox="0 0 860 280" class="diagram-svg" role="img" aria-label="从静态 RAG 管线演进到 Agentic RAG 闭环">
    <defs>
      <marker id="arr-l03" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--accent)"/>
      </marker>
    </defs>

    <!-- 1. Indexing -->
    <rect x="18" y="34" width="184" height="110" rx="14" class="svg-box-subtle"/>
    <text x="110" y="60" text-anchor="middle" class="svg-kicker">1. INDEXING 索引</text>
    <text x="110" y="84" text-anchor="middle" class="svg-title-sm">切块与上下文补全</text>
    <text x="110" y="106" text-anchor="middle" class="svg-sub">Contextual · Late Chunking</text>
    <text x="110" y="126" text-anchor="middle" class="svg-sub">RAPTOR · GraphRAG · HNSW</text>

    <!-- 2. Retrieval -->
    <rect x="234" y="34" width="204" height="110" rx="14" class="svg-box-primary"/>
    <text x="336" y="60" text-anchor="middle" class="svg-kicker-accent">2. RETRIEVAL 检索</text>
    <text x="336" y="84" text-anchor="middle" class="svg-title-sm">混合召回 + 精排</text>
    <text x="336" y="106" text-anchor="middle" class="svg-sub">BM25(字面) + DPR(语义)</text>
    <text x="336" y="126" text-anchor="middle" class="svg-sub">RRF 融合 → ColBERT / Cross</text>

    <!-- 3. Reader -->
    <rect x="470" y="34" width="164" height="110" rx="14" class="svg-box-card"/>
    <text x="552" y="60" text-anchor="middle" class="svg-kicker">3. READER 生成</text>
    <text x="552" y="84" text-anchor="middle" class="svg-title-sm">证据注入与生成</text>
    <text x="552" y="106" text-anchor="middle" class="svg-sub">防 Lost in the Middle</text>
    <text x="552" y="126" text-anchor="middle" class="svg-sub">保留 Citations 引用</text>

    <!-- 4. Output -->
    <rect x="666" y="48" width="176" height="82" rx="14" class="svg-box-card"/>
    <text x="754" y="76" text-anchor="middle" class="svg-kicker">4. OUTPUT</text>
    <text x="754" y="100" text-anchor="middle" class="svg-title-sm">可溯源最终回答</text>
    <text x="754" y="118" text-anchor="middle" class="svg-sub">Grounded + Verifiable</text>

    <!-- Arrows -->
    <path d="M 202 89 L 226 89" class="svg-line-accent" marker-end="url(#arr-l03)"/>
    <path d="M 438 89 L 462 89" class="svg-line-accent" marker-end="url(#arr-l03)"/>
    <path d="M 634 89 L 658 89" class="svg-line-accent" marker-end="url(#arr-l03)"/>

    <!-- Agentic RAG Loop Box -->
    <rect x="274" y="186" width="340" height="72" rx="14" class="svg-box-primary"/>
    <text x="444" y="210" text-anchor="middle" class="svg-kicker-accent">AGENTIC RAG · 自主决策闭环</text>
    <text x="444" y="232" text-anchor="middle" class="svg-sub">① 要不要检索？ · ② 改写什么 Query？ · ③ 何时停止？</text>
    <text x="444" y="249" text-anchor="middle" class="svg-sub">Self-RAG · CRAG · Search-R1</text>

    <!-- Reader -> Loop -> Retrieval -->
    <path d="M 552 144 L 552 178" class="svg-line-dashed" marker-end="url(#arr-l03)"/>
    <path d="M 336 186 L 336 152" class="svg-line-dashed" marker-end="url(#arr-l03)"/>
    <rect x="234" y="154" width="94" height="20" rx="6" class="svg-pill"/>
    <text x="281" y="168" text-anchor="middle" class="svg-pill-text">证据不足再查</text>
  </svg>
</figure>
""",
}


class MarkdownRenderer:
    """Clean, deterministic Markdown -> HTML renderer tailored for CS329Z study guides."""

    def __init__(self, page_id: str):
        self.page_id = page_id
        self.toc: List[Tuple[int, str, str]] = []  # (level, id, plain_title)
        self.heading_idx = 0
        self.checkbox_idx = 0
        self.code_idx = 0

    def render(self, md_text: str) -> str:
        lines = md_text.replace("\r\n", "\n").split("\n")
        # Drop the top H1 since we render a bespoke Hero header card
        if lines and lines[0].startswith("# "):
            lines = lines[1:]
        return self._render_blocks(lines)

    def _strip_tags_and_emoji(self, text: str) -> str:
        plain = re.sub(r"<[^>]+>", "", text)
        plain = re.sub(r"`([^`]+)`", r"\1", plain)
        plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", plain)
        plain = re.sub(r"\*\*([^*]+)\*\*", r"\1", plain)
        plain = re.sub(r"\*([^*]+)\*", r"\1", plain)
        plain = re.sub(r"^[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\s]+", "", plain)
        return plain.strip()

    def _render_inline(self, text: str) -> str:
        placeholders: Dict[str, str] = {}

        def stash(replacement: str) -> str:
            key = f"\x00PH{len(placeholders)}\x00"
            placeholders[key] = replacement
            return key

        # 1. Protect inline <br> tags
        text = re.sub(r"<br\s*/?>", lambda _: stash("<br>"), text)

        # 2. Protect inline code spans `...`
        def repl_code(m: re.Match) -> str:
            return stash(f"<code>{html.escape(m.group(1))}</code>")

        text = re.sub(r"`([^`]+)`", repl_code, text)

        # 3. Protect display math $$...$$ inside list items & inline math $...$
        def repl_display_math(m: re.Match) -> str:
            inner = m.group(1).strip()
            return stash(f'<div class="math-block">$${html.escape(inner)}$$</div>')

        text = re.sub(r"\$\$([^$]+?)\$\$", repl_display_math, text)

        def repl_math(m: re.Match) -> str:
            inner = m.group(1)
            return stash(f'<span class="math-inline">${html.escape(inner)}$</span>')

        text = re.sub(r"(?<!\$)\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\$)", repl_math, text)

        # 4. Protect links [label](url)
        def repl_link(m: re.Match) -> str:
            label_raw = m.group(1)
            url = m.group(2).strip()
            # Recursively render bold/italic inside label
            label_html = self._format_emphasis(html.escape(label_raw))
            for k, v in placeholders.items():
                label_html = label_html.replace(k, v)
            is_ext = url.startswith("http://") or url.startswith("https://")
            attrs = ' target="_blank" rel="noopener noreferrer"' if is_ext else ""
            ext_icon = '<span class="ext-arrow" aria-hidden="true">↗</span>' if is_ext else ""
            return stash(f'<a href="{html.escape(url, quote=True)}"{attrs}>{label_html}{ext_icon}</a>')

        text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", repl_link, text)

        # 5. Escape remaining raw HTML
        text = html.escape(text)

        # 6. Bold & italic
        text = self._format_emphasis(text)

        # 7. Restore placeholders (multiple passes in case of nesting)
        for _ in range(3):
            changed = False
            for k, v in placeholders.items():
                if k in text:
                    text = text.replace(k, v)
                    changed = True
            if not changed:
                break
        return text

    @staticmethod
    def _format_emphasis(text: str) -> str:
        text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
        text = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"<em>\1</em>", text)
        return text

    def _render_blocks(self, lines: List[str]) -> str:
        out: List[str] = []
        i = 0
        n = len(lines)

        while i < n:
            line = lines[i]
            stripped = line.strip()

            # Blank line
            if not stripped:
                i += 1
                continue

            # Horizontal rule
            if re.match(r"^-{3,}$", stripped) or re.match(r"^\*{3,}$", stripped):
                out.append('<hr class="section-divider">')
                i += 1
                continue

            # Display math block $$...$$
            if stripped.startswith("$$"):
                if stripped.endswith("$$") and len(stripped) > 4:
                    math_body = stripped[2:-2].strip()
                    out.append(f'<div class="math-block">$${html.escape(math_body)}$$</div>')
                    i += 1
                    continue
                math_lines = [stripped[2:]]
                i += 1
                while i < n and not lines[i].strip().endswith("$$"):
                    math_lines.append(lines[i])
                    i += 1
                if i < n:
                    math_lines.append(lines[i].strip()[:-2])
                    i += 1
                math_body = "\n".join(math_lines).strip()
                out.append(f'<div class="math-block">$${html.escape(math_body)}$$</div>')
                continue

            # <details> collapsible block (supports <details> and <details open>)
            m_det = re.match(r"^<details(\s+open)?>$", stripped)
            if m_det:
                is_open = " open" if m_det.group(1) else ""
                i += 1
                summary_html = "展开更多"
                body_lines: List[str] = []
                while i < n and not lines[i].strip().startswith("</details>"):
                    cur = lines[i].strip()
                    m_sum = re.match(r"^<summary>(.*)</summary>$", cur)
                    if m_sum:
                        summary_html = re.sub(r"</?b>", "", m_sum.group(1)).strip()
                    else:
                        body_lines.append(lines[i])
                    i += 1
                if i < n:
                    i += 1
                inner_html = self._render_blocks(body_lines)
                out.append(
                    f'<details class="accordion"{is_open}>'
                    f'<summary><span class="acc-title">{summary_html}</span>'
                    f'<span class="acc-chevron" aria-hidden="true">▾</span></summary>'
                    f'<div class="accordion-body">{inner_html}</div>'
                    f"</details>"
                )
                continue

            # Fenced code block (including mermaid -> bespoke SVG)
            m_fence = re.match(r"^```([a-zA-Z0-9_-]*)\s*$", stripped)
            if m_fence:
                lang = m_fence.group(1).lower()
                i += 1
                code_lines: List[str] = []
                while i < n and not lines[i].strip().startswith("```"):
                    code_lines.append(lines[i])
                    i += 1
                if i < n:
                    i += 1
                code_str = "\n".join(code_lines)
                if lang == "mermaid" and self.page_id in DIAGRAMS:
                    out.append(DIAGRAMS[self.page_id])
                else:
                    self.code_idx += 1
                    lang_label = lang.upper() if lang else "TEXT"
                    out.append(
                        f'<div class="code-card">'
                        f'<div class="code-bar">'
                        f'<span class="code-lang">{html.escape(lang_label)}</span>'
                        f'<button type="button" class="copy-btn" data-copy-target="code-{self.code_idx}">复制代码</button>'
                        f"</div>"
                        f'<pre><code id="code-{self.code_idx}">{html.escape(code_str)}</code></pre>'
                        f"</div>"
                    )
                continue

            # Headings ## / ### / ####
            m_h = re.match(r"^(#{2,4})\s+(.*)$", stripped)
            if m_h:
                level = len(m_h.group(1))
                raw_title = m_h.group(2).strip()
                self.heading_idx += 1
                hid = f"sec-{self.heading_idx}"
                if level in (2, 3):
                    self.toc.append((level, hid, self._strip_tags_and_emoji(raw_title)))
                rendered_title = self._render_inline(raw_title)
                out.append(
                    f'<h{level} id="{hid}" class="md-h{level}">'
                    f"{rendered_title}"
                    f'<a class="anchor-link" href="#{hid}" aria-label="Link to section">#</a>'
                    f"</h{level}>"
                )
                i += 1
                continue

            # Blockquote & GitHub Callout (> [!IMPORTANT] / [!TIP] / [!WARNING])
            if stripped.startswith(">"):
                q_lines: List[str] = []
                while i < n and lines[i].strip().startswith(">"):
                    q_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                    i += 1
                m_call = re.match(r"^\[!(IMPORTANT|TIP|WARNING|NOTE|CAUTION)\]\s*$", q_lines[0])
                if m_call:
                    kind = m_call.group(1).lower()
                    label_map = {
                        "important": ("核心重点", "◆"),
                        "tip": ("实战建议", "✦"),
                        "warning": ("避坑警示", "▲"),
                        "note": ("补充说明", "●"),
                        "caution": ("风险提示", "▲"),
                    }
                    label, icon = label_map[kind]
                    inner_md = "\n".join(q_lines[1:])
                    inner_html = self._render_blocks(inner_md.split("\n"))
                    out.append(
                        f'<div class="callout callout-{kind}">'
                        f'<div class="callout-title"><span class="callout-icon">{icon}</span>{label}</div>'
                        f'<div class="callout-body">{inner_html}</div>'
                        f"</div>"
                    )
                else:
                    # Join lines preserving trailing two-space line breaks
                    parts = [self._render_inline(ql) for ql in q_lines if ql.strip()]
                    out.append(f'<blockquote class="md-quote">{"<br>".join(parts)}</blockquote>')
                continue

            # Pipe Table
            if stripped.startswith("|") and i + 1 < n and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
                header_cells = self._split_table_row(lines[i])
                align_cells = self._split_table_row(lines[i + 1])
                aligns = [self._parse_align(c) for c in align_cells]
                i += 2
                rows: List[List[str]] = []
                while i < n and lines[i].strip().startswith("|"):
                    rows.append(self._split_table_row(lines[i]))
                    i += 1

                # Detect top metadata 2-column table ("维度 | 详情") to style subtly
                is_meta = len(header_cells) == 2 and header_cells[0].strip() == "维度"
                tbl_cls = "md-table meta-table" if is_meta else "md-table"

                thead = "<thead><tr>" + "".join(
                    f'<th style="text-align:{aligns[idx] if idx < len(aligns) else "left"}">'
                    f"{self._render_inline(c)}</th>"
                    for idx, c in enumerate(header_cells)
                ) + "</tr></thead>"

                tbody_rows = []
                for r in rows:
                    tds = []
                    for idx in range(len(header_cells)):
                        val = r[idx] if idx < len(r) else ""
                        al = aligns[idx] if idx < len(aligns) else "left"
                        tds.append(f'<td style="text-align:{al}">{self._render_inline(val)}</td>')
                    tbody_rows.append("<tr>" + "".join(tds) + "</tr>")

                out.append(f'<div class="table-wrap"><table class="{tbl_cls}">{thead}<tbody>{"".join(tbody_rows)}</tbody></table></div>')
                continue

            # Unordered / Task list (supports 1 level of nested bullets)
            if re.match(r"^[-*]\s+", stripped):
                list_items, i = self._parse_list(lines, i, ordered=False)
                out.append(list_items)
                continue

            # Ordered list (supports 1 level of nested bullets)
            if re.match(r"^\d+\.\s+", stripped):
                list_items, i = self._parse_list(lines, i, ordered=True)
                out.append(list_items)
                continue

            # Paragraph
            p_lines = [stripped]
            i += 1
            while i < n:
                nxt = lines[i].strip()
                if (
                    not nxt
                    or nxt.startswith("#")
                    or nxt.startswith(">")
                    or nxt.startswith("```")
                    or nxt.startswith("|")
                    or nxt.startswith("<details>")
                    or nxt.startswith("$$")
                    or re.match(r"^[-*]\s+", nxt)
                    or re.match(r"^\d+\.\s+", nxt)
                    or re.match(r"^-{3,}$", nxt)
                ):
                    break
                p_lines.append(nxt)
                i += 1
            out.append(f'<p class="md-p">{" ".join(self._render_inline(pl) for pl in p_lines)}</p>')

        return "\n".join(out)

    def _parse_list(self, lines: List[str], start: int, ordered: bool) -> Tuple[str, int]:
        n = len(lines)
        i = start
        items: List[Tuple[str, List[str], Optional[str]]] = []  # (text, sub_items, checkbox_id)
        pat_top = r"^\d+\.\s+(.*)$" if ordered else r"^[-*]\s+(.*)$"
        is_checklist = False

        while i < n:
            raw = lines[i]
            if not raw.strip():
                # Peek if list continues after blank line only for same list type? No, stop on blank line.
                break
            indent = len(raw) - len(raw.lstrip(" "))
            stripped = raw.strip()

            if indent >= 2 and items:
                m_sub = re.match(r"^(?:[-*]|\d+\.)\s+(.*)$", stripped)
                if m_sub:
                    items[-1][1].append(m_sub.group(1))
                    i += 1
                    continue
                else:
                    # Continuation line of last sub-item (if any) or parent item
                    if items[-1][1]:
                        items[-1][1][-1] = items[-1][1][-1] + " " + stripped
                    else:
                        items[-1] = (items[-1][0] + " " + stripped, items[-1][1], items[-1][2])
                    i += 1
                    continue

            if indent == 0:
                m_top = re.match(pat_top, stripped)
                if not m_top:
                    break
                content = m_top.group(1)
                cb_id: Optional[str] = None
                m_cb = re.match(r"^\[([ xX])\]\s+(.*)$", content)
                if m_cb:
                    is_checklist = True
                    self.checkbox_idx += 1
                    cb_id = f"{self.page_id}-cb-{self.checkbox_idx}"
                    content = m_cb.group(2)
                items.append((content, [], cb_id))
                i += 1
            else:
                break

        tag = "ol" if ordered else "ul"
        cls = "checklist" if is_checklist else ("md-ol" if ordered else "md-ul")
        li_htmls: List[str] = []
        for text, subs, cb_id in items:
            sub_html = ""
            if subs:
                sub_lis = "".join(f"<li>{self._render_inline(s)}</li>" for s in subs)
                sub_html = f'<ul class="md-ul nested">{sub_lis}</ul>'
            if cb_id:
                li_htmls.append(
                    f'<li class="check-item">'
                    f'<label class="check-label">'
                    f'<input type="checkbox" class="study-cb" data-cb-id="{cb_id}">'
                    f'<span class="check-box" aria-hidden="true"></span>'
                    f'<span class="check-text">{self._render_inline(text)}</span>'
                    f"</label>{sub_html}</li>"
                )
            else:
                li_htmls.append(f"<li>{self._render_inline(text)}{sub_html}</li>")

        return f'<{tag} class="{cls}">{"".join(li_htmls)}</{tag}>', i

    @staticmethod
    def _split_table_row(line: str) -> List[str]:
        s = line.strip()
        if s.startswith("|"):
            s = s[1:]
        if s.endswith("|"):
            s = s[:-1]
        return [c.strip() for c in s.split("|")]

    @staticmethod
    def _parse_align(cell: str) -> str:
        c = cell.strip()
        if c.startswith(":") and c.endswith(":"):
            return "center"
        if c.endswith(":"):
            return "right"
        return "left"


CSS = r"""
:root {
  --bg: #FAF9F6;
  --surface: #FFFFFF;
  --surface-subtle: #F4F2EC;
  --border: #E7E4DC;
  --border-strong: #D6D1C6;
  --text: #1C1917;
  --text-secondary: #44403C;
  --text-muted: #78716C;
  --accent: #8C1515;
  --accent-hover: #6E1010;
  --accent-soft: #FDF2F2;
  --accent-border: #F2C9C9;
  --tip-bg: #F0FDF4;
  --tip-border: #86EFAC;
  --tip-text: #166534;
  --warn-bg: #FFFBEB;
  --warn-border: #FCD34D;
  --warn-text: #92400E;
  --code-bg: #1E1E24;
  --code-text: #F3F4F6;
  --inline-code-bg: #F1EFEA;
  --inline-code-text: #8C1515;
  --shadow-sm: 0 1px 2px rgba(28, 25, 23, 0.05);
  --shadow-md: 0 8px 24px rgba(28, 25, 23, 0.06);
  --radius: 14px;
  --sidebar-w: 272px;
  --toc-w: 232px;
}

[data-theme="dark"] {
  --bg: #0E1015;
  --surface: #151922;
  --surface-subtle: #1C212D;
  --border: #262C3B;
  --border-strong: #374054;
  --text: #ECEEF2;
  --text-secondary: #CBD2DF;
  --text-muted: #8E99AD;
  --accent: #F06A6A;
  --accent-hover: #FF8787;
  --accent-soft: rgba(240, 106, 106, 0.12);
  --accent-border: rgba(240, 106, 106, 0.34);
  --tip-bg: rgba(34, 197, 94, 0.10);
  --tip-border: rgba(74, 222, 128, 0.35);
  --tip-text: #86EFAC;
  --warn-bg: rgba(245, 158, 11, 0.11);
  --warn-border: rgba(251, 191, 36, 0.35);
  --warn-text: #FCD34D;
  --code-bg: #0B0D12;
  --code-text: #E5E7EB;
  --inline-code-bg: #202634;
  --inline-code-text: #FCA5A5;
  --shadow-sm: 0 1px 3px rgba(0, 0, 0, 0.28);
  --shadow-md: 0 12px 28px rgba(0, 0, 0, 0.35);
}

*, *::before, *::after { box-sizing: border-box; }

html {
  scroll-behavior: smooth;
  font-size: 16px;
}

body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Noto Sans SC", "Microsoft YaHei", sans-serif;
  line-height: 1.78;
  -webkit-font-smoothing: antialiased;
  transition: background-color 0.2s ease, color 0.2s ease;
}

/* Reading Progress Bar */
.read-progress {
  position: fixed;
  top: 0;
  left: 0;
  height: 3px;
  width: 0%;
  background: linear-gradient(90deg, var(--accent), #D97706);
  z-index: 1000;
  transition: width 0.08s linear;
}

/* Layout Shell */
.layout {
  display: flex;
  min-height: 100vh;
}

/* Left Sidebar */
.sidebar {
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  width: var(--sidebar-w);
  background: var(--surface);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  z-index: 200;
  transition: transform 0.24s ease, background-color 0.2s ease;
}

.brand {
  padding: 22px 20px 18px;
  border-bottom: 1px solid var(--border);
}

.brand-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--accent);
  background: var(--accent-soft);
  border: 1px solid var(--accent-border);
  padding: 3px 9px;
  border-radius: 999px;
  margin-bottom: 10px;
}

.brand-title {
  margin: 0;
  font-size: 18px;
  font-weight: 800;
  letter-spacing: -0.02em;
  line-height: 1.25;
}

.brand-sub {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: var(--text-muted);
}

.nav-scroll {
  flex: 1;
  overflow-y: auto;
  padding: 16px 12px;
}

.nav-section-label {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--text-muted);
  padding: 0 10px 8px;
}

.nav-list {
  list-style: none;
  margin: 0 0 22px;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.nav-link {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 10px 12px;
  border-radius: 10px;
  text-decoration: none;
  color: var(--text-secondary);
  transition: all 0.16s ease;
  border: 1px solid transparent;
}

.nav-link:hover {
  background: var(--surface-subtle);
  color: var(--text);
}

.nav-link.active {
  background: var(--accent-soft);
  border-color: var(--accent-border);
  color: var(--accent);
}

.nav-badge {
  flex-shrink: 0;
  width: 34px;
  height: 28px;
  border-radius: 8px;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11.5px;
  font-weight: 700;
  color: var(--text-muted);
}

.nav-link.active .nav-badge {
  background: var(--accent);
  border-color: var(--accent);
  color: #FFFFFF;
}

.nav-meta {
  min-width: 0;
  flex: 1;
}

.nav-name {
  display: block;
  font-size: 13.5px;
  font-weight: 650;
  line-height: 1.3;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.nav-desc {
  display: block;
  font-size: 11.5px;
  color: var(--text-muted);
  margin-top: 2px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.nav-quick-links {
  list-style: none;
  margin: 0;
  padding: 0 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.nav-quick-links a {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 7px 10px;
  border-radius: 8px;
  font-size: 12.5px;
  color: var(--text-muted);
  text-decoration: none;
  transition: background 0.15s ease, color 0.15s ease;
}

.nav-quick-links a:hover {
  background: var(--surface-subtle);
  color: var(--text);
}

.sidebar-footer {
  padding: 12px 14px;
  border-top: 1px solid var(--border);
  display: flex;
  gap: 8px;
}

.tool-btn {
  flex: 1;
  appearance: none;
  border: 1px solid var(--border);
  background: var(--surface-subtle);
  color: var(--text-secondary);
  font-size: 12.5px;
  font-weight: 600;
  padding: 8px 10px;
  border-radius: 9px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  transition: all 0.15s ease;
}

.tool-btn:hover {
  border-color: var(--border-strong);
  color: var(--text);
}

/* Mobile Header */
.mobile-bar {
  display: none;
  position: sticky;
  top: 0;
  z-index: 150;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  padding: 12px 16px;
  align-items: center;
  justify-content: space-between;
}

.mobile-menu-btn {
  border: 1px solid var(--border);
  background: var(--surface-subtle);
  color: var(--text);
  border-radius: 8px;
  padding: 6px 11px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}

.scrim {
  display: none;
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  z-index: 180;
}

/* Main Content Area */
.main-wrap {
  flex: 1;
  margin-left: var(--sidebar-w);
  margin-right: var(--toc-w);
  min-width: 0;
}

.content-container {
  max-width: 840px;
  margin: 0 auto;
  padding: 36px 36px 84px;
}

/* Hero Card */
.hero {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 18px;
  padding: 28px 30px 26px;
  box-shadow: var(--shadow-md);
  margin-bottom: 28px;
  position: relative;
  overflow: hidden;
}

.hero::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 4px;
  background: linear-gradient(90deg, var(--accent), #C2410C, #D97706);
}

.hero-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}

.hero-badge {
  font-size: 11px;
  font-weight: 750;
  letter-spacing: 0.08em;
  color: var(--accent);
  background: var(--accent-soft);
  border: 1px solid var(--accent-border);
  padding: 4px 10px;
  border-radius: 999px;
}

.progress-chip {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  padding: 4px 11px;
  border-radius: 999px;
}

.progress-chip.done {
  color: var(--tip-text);
  background: var(--tip-bg);
  border-color: var(--tip-border);
}

.hero h1 {
  margin: 0 0 10px;
  font-size: clamp(24px, 3vw, 31px);
  font-weight: 850;
  letter-spacing: -0.025em;
  line-height: 1.25;
}

.hero-desc {
  margin: 0 0 20px;
  font-size: 15px;
  color: var(--text-secondary);
  line-height: 1.65;
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 9px 15px;
  border-radius: 10px;
  font-size: 13.5px;
  font-weight: 650;
  text-decoration: none;
  transition: all 0.16s ease;
}

.btn-primary {
  background: var(--accent);
  color: #FFFFFF;
  border: 1px solid var(--accent);
}

.btn-primary:hover {
  background: var(--accent-hover);
  border-color: var(--accent-hover);
  transform: translateY(-1px);
}

.btn-ghost {
  background: var(--surface-subtle);
  color: var(--text);
  border: 1px solid var(--border);
}

.btn-ghost:hover {
  border-color: var(--border-strong);
  transform: translateY(-1px);
}

/* Typography & Markdown Blocks */
.article a {
  color: var(--accent);
  text-decoration: none;
  border-bottom: 1px solid var(--accent-border);
  transition: border-color 0.15s ease, color 0.15s ease;
}

.article a:hover {
  color: var(--accent-hover);
  border-bottom-color: var(--accent-hover);
}

.ext-arrow {
  font-size: 0.78em;
  margin-left: 2px;
  opacity: 0.75;
}

.md-h2 {
  margin: 44px 0 16px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--border);
  font-size: 22px;
  font-weight: 800;
  letter-spacing: -0.02em;
  line-height: 1.35;
  scroll-margin-top: 24px;
}

.md-h3 {
  margin: 28px 0 12px;
  font-size: 17.5px;
  font-weight: 750;
  letter-spacing: -0.015em;
  line-height: 1.4;
  scroll-margin-top: 24px;
}

.md-h4 {
  margin: 20px 0 8px;
  font-size: 15.5px;
  font-weight: 700;
  color: var(--text-secondary);
}

.anchor-link {
  margin-left: 8px;
  font-size: 0.8em;
  color: var(--text-muted) !important;
  border: none !important;
  opacity: 0;
  transition: opacity 0.15s ease;
}

.md-h2:hover .anchor-link,
.md-h3:hover .anchor-link { opacity: 0.7; }

.md-p {
  margin: 0 0 14px;
  color: var(--text-secondary);
}

.section-divider {
  border: 0;
  height: 1px;
  background: var(--border);
  margin: 30px 0;
}

code {
  font-family: "SF Mono", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 0.87em;
  background: var(--inline-code-bg);
  color: var(--inline-code-text);
  padding: 2px 6px;
  border-radius: 6px;
}

/* Callouts */
.callout {
  border-radius: var(--radius);
  padding: 16px 20px;
  margin: 20px 0;
  border: 1px solid var(--border);
  border-left-width: 4px;
}

.callout-important {
  background: var(--accent-soft);
  border-color: var(--accent-border);
  border-left-color: var(--accent);
}

.callout-tip {
  background: var(--tip-bg);
  border-color: var(--tip-border);
  border-left-color: #16A34A;
}

.callout-warning, .callout-caution {
  background: var(--warn-bg);
  border-color: var(--warn-border);
  border-left-color: #D97706;
}

.callout-note {
  background: var(--surface-subtle);
  border-left-color: var(--text-muted);
}

.callout-title {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 13px;
  font-weight: 800;
  letter-spacing: 0.04em;
  margin-bottom: 8px;
}

.callout-important .callout-title { color: var(--accent); }
.callout-tip .callout-title { color: var(--tip-text); }
.callout-warning .callout-title { color: var(--warn-text); }

.callout-body p:last-child,
.callout-body ol:last-child,
.callout-body ul:last-child { margin-bottom: 0; }

.md-quote {
  margin: 18px 0;
  padding: 14px 18px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-left: 4px solid var(--accent);
  border-radius: 0 12px 12px 0;
  color: var(--text-secondary);
  font-size: 14.5px;
}

/* Tables */
.table-wrap {
  width: 100%;
  overflow-x: auto;
  margin: 18px 0 24px;
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: var(--surface);
  box-shadow: var(--shadow-sm);
}

.md-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
  line-height: 1.6;
}

.md-table th {
  background: var(--surface-subtle);
  color: var(--text);
  font-weight: 750;
  padding: 11px 14px;
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}

.md-table td {
  padding: 11px 14px;
  border-bottom: 1px solid var(--border);
  color: var(--text-secondary);
  vertical-align: top;
}

.md-table tbody tr:last-child td { border-bottom: none; }
.md-table tbody tr:hover td { background: var(--surface-subtle); }

.meta-table th:first-child,
.meta-table td:first-child {
  width: 120px;
  white-space: nowrap;
  font-weight: 650;
  color: var(--text);
}

/* Lists */
.md-ul, .md-ol {
  margin: 10px 0 18px;
  padding-left: 22px;
  color: var(--text-secondary);
}

.md-ul li, .md-ol li {
  margin-bottom: 7px;
}

.md-ul.nested {
  margin: 6px 0 4px;
}

/* Interactive Checklist */
.checklist {
  list-style: none;
  padding: 14px 18px;
  margin: 16px 0 22px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow-sm);
}

.check-item {
  padding: 8px 0;
  border-bottom: 1px dashed var(--border);
}

.check-item:last-child { border-bottom: none; }

.check-label {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  cursor: pointer;
  user-select: none;
}

.study-cb {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.check-box {
  flex-shrink: 0;
  width: 19px;
  height: 19px;
  margin-top: 4px;
  border-radius: 6px;
  border: 2px solid var(--border-strong);
  background: var(--bg);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s ease;
}

.study-cb:checked + .check-box {
  background: #16A34A;
  border-color: #16A34A;
}

.study-cb:checked + .check-box::after {
  content: "✓";
  color: #FFFFFF;
  font-size: 12px;
  font-weight: 800;
}

.study-cb:checked ~ .check-text {
  color: var(--text-muted);
  text-decoration: line-through;
}

/* Code Blocks */
.code-card {
  margin: 18px 0 22px;
  border-radius: var(--radius);
  overflow: hidden;
  border: 1px solid var(--border);
  background: var(--code-bg);
  box-shadow: var(--shadow-sm);
}

.code-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 14px;
  background: rgba(255, 255, 255, 0.05);
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.code-lang {
  font-family: "SF Mono", ui-monospace, monospace;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: #9CA3AF;
}

.copy-btn {
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: rgba(255, 255, 255, 0.08);
  color: #E5E7EB;
  font-size: 11.5px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 7px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.copy-btn:hover { background: rgba(255, 255, 255, 0.16); }

.code-card pre {
  margin: 0;
  padding: 16px 18px;
  overflow-x: auto;
}

.code-card pre code {
  background: transparent;
  color: var(--code-text);
  padding: 0;
  font-size: 13px;
  line-height: 1.65;
}

/* Accordion (<details>) */
.accordion {
  margin: 18px 0 24px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
}

.accordion summary {
  list-style: none;
  cursor: pointer;
  padding: 14px 18px;
  font-size: 14.5px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: var(--surface-subtle);
  transition: background 0.15s ease;
}

.accordion summary::-webkit-details-marker { display: none; }
.accordion[open] summary { border-bottom: 1px solid var(--border); }
.accordion[open] .acc-chevron { transform: rotate(180deg); }
.acc-chevron { transition: transform 0.2s ease; color: var(--text-muted); }

.accordion-body {
  padding: 14px 20px;
}

/* Math Blocks */
.math-block {
  margin: 18px 0;
  padding: 16px 20px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow-x: auto;
  text-align: center;
}

/* Bespoke SVG Diagrams */
.diagram-card {
  margin: 22px 0 28px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 18px 20px 14px;
  box-shadow: var(--shadow-md);
}

.diagram-header {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.diagram-tag {
  font-size: 10.5px;
  font-weight: 800;
  letter-spacing: 0.08em;
  color: var(--accent);
  background: var(--accent-soft);
  border: 1px solid var(--accent-border);
  padding: 2px 8px;
  border-radius: 6px;
}

.diagram-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--text);
}

.diagram-svg {
  width: 100%;
  height: auto;
  display: block;
}

.svg-box-subtle { fill: var(--surface-subtle); stroke: var(--border-strong); stroke-width: 1.5; }
.svg-box-card { fill: var(--surface); stroke: var(--border-strong); stroke-width: 1.5; }
.svg-box-primary { fill: var(--accent-soft); stroke: var(--accent); stroke-width: 1.8; }
.svg-kicker { font-size: 10px; font-weight: 800; letter-spacing: 0.08em; fill: var(--text-muted); }
.svg-kicker-accent { font-size: 10px; font-weight: 800; letter-spacing: 0.08em; fill: var(--accent); }
.svg-title { font-size: 15px; font-weight: 800; fill: var(--text); }
.svg-title-sm { font-size: 13.5px; font-weight: 750; fill: var(--text); }
.svg-sub { font-size: 11.5px; fill: var(--text-secondary); }
.svg-line-accent { fill: none; stroke: var(--accent); stroke-width: 2; }
.svg-line-muted { fill: none; stroke: var(--text-muted); stroke-width: 1.6; }
.svg-line-dashed { fill: none; stroke: var(--accent); stroke-width: 1.8; stroke-dasharray: 6 4; }
.svg-pill { fill: var(--surface); stroke: var(--accent-border); stroke-width: 1.2; }
.svg-pill-text { font-size: 11px; font-weight: 700; fill: var(--accent); }
.svg-edge-label { font-size: 11px; font-weight: 600; fill: var(--text-muted); }

/* Prev / Next Pagination */
.pager {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 14px;
  margin-top: 48px;
  padding-top: 28px;
  border-top: 1px solid var(--border);
}

.pager-card {
  display: block;
  padding: 16px 18px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  text-decoration: none;
  transition: all 0.16s ease;
}

.pager-card:hover {
  border-color: var(--accent);
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.pager-card.next { text-align: right; }

.pager-dir {
  display: block;
  font-size: 11.5px;
  font-weight: 700;
  color: var(--text-muted);
  margin-bottom: 4px;
}

.pager-title {
  display: block;
  font-size: 15px;
  font-weight: 750;
  color: var(--text);
}

/* Right Sticky TOC */
.toc {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  width: var(--toc-w);
  padding: 36px 18px 24px 12px;
  overflow-y: auto;
}

.toc-title {
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--text-muted);
  margin: 0 0 12px 10px;
}

.toc-list {
  list-style: none;
  margin: 0;
  padding: 0;
  border-left: 1px solid var(--border);
}

.toc-link {
  display: block;
  padding: 5px 10px 5px 12px;
  font-size: 12.5px;
  line-height: 1.45;
  color: var(--text-muted);
  text-decoration: none;
  border-left: 2px solid transparent;
  margin-left: -1px;
  transition: all 0.15s ease;
}

.toc-link.lvl-3 {
  padding-left: 22px;
  font-size: 12px;
}

.toc-link:hover { color: var(--text); }

.toc-link.active {
  color: var(--accent);
  border-left-color: var(--accent);
  font-weight: 650;
}

/* Overview Dashboard Widgets */
.dashboard-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 14px;
  margin: 0 0 22px;
}

.pillar-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 16px 18px;
  box-shadow: var(--shadow-sm);
}

.pillar-num {
  display: inline-block;
  font-size: 10.5px;
  font-weight: 800;
  letter-spacing: 0.08em;
  color: var(--accent);
  background: var(--accent-soft);
  border: 1px solid var(--accent-border);
  padding: 2px 8px;
  border-radius: 6px;
  margin-bottom: 8px;
}

.pillar-card h3 {
  margin: 0 0 6px;
  font-size: 15.5px;
  font-weight: 800;
  color: var(--text);
}

.pillar-card p {
  margin: 0;
  font-size: 13px;
  line-height: 1.55;
  color: var(--text-muted);
}

.quickstart-section {
  margin: 0 0 26px;
}

.section-kicker {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 0 0 12px;
}

.section-kicker span {
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--text-muted);
}

.lesson-cards {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 14px;
}

.lesson-card {
  display: flex;
  flex-direction: column;
  text-decoration: none;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 16px 18px;
  box-shadow: var(--shadow-sm);
  transition: all 0.18s ease;
}

.lesson-card:hover {
  border-color: var(--accent);
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.lesson-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.lesson-tag {
  font-size: 11px;
  font-weight: 800;
  color: #FFFFFF;
  background: var(--accent);
  padding: 2px 8px;
  border-radius: 6px;
}

.lesson-time {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-muted);
}

.lesson-card h3 {
  margin: 0 0 6px;
  font-size: 15px;
  font-weight: 800;
  color: var(--text);
  line-height: 1.35;
}

.lesson-card p {
  margin: 0 0 12px;
  font-size: 12.8px;
  line-height: 1.55;
  color: var(--text-secondary);
  flex: 1;
}

.lesson-card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  font-weight: 700;
  color: var(--accent);
  padding-top: 10px;
  border-top: 1px dashed var(--border);
}

.lesson-status {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-muted);
}

.lesson-status.done { color: var(--tip-text); }

/* Grading Stacked Bar */
.grade-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 16px 18px;
  margin: 0 0 26px;
  box-shadow: var(--shadow-sm);
}

.grade-bar {
  display: flex;
  height: 10px;
  border-radius: 999px;
  overflow: hidden;
  gap: 2px;
  margin: 10px 0 12px;
}

.grade-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 18px;
  font-size: 12.5px;
  color: var(--text-secondary);
}

.grade-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.grade-dot {
  width: 9px;
  height: 9px;
  border-radius: 3px;
}

/* Lecture KPI Strip & 4-Step Mini Timeline */
.kpi-strip {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  margin: 0 0 18px;
}

.kpi-box {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 12px 15px;
  box-shadow: var(--shadow-sm);
}

.kpi-label {
  display: block;
  font-size: 11px;
  font-weight: 700;
  color: var(--text-muted);
  margin-bottom: 3px;
}

.kpi-value {
  display: block;
  font-size: 14.5px;
  font-weight: 800;
  color: var(--text);
}

.step-strip {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  margin: 0 0 26px;
}

.step-box {
  background: var(--surface);
  border: 1px solid var(--border);
  border-top: 3px solid var(--accent);
  border-radius: 12px;
  padding: 12px 14px;
  box-shadow: var(--shadow-sm);
}

.step-time {
  display: block;
  font-size: 11px;
  font-weight: 800;
  color: var(--accent);
  margin-bottom: 4px;
}

.step-title {
  display: block;
  font-size: 13.5px;
  font-weight: 750;
  color: var(--text);
  margin-bottom: 2px;
}

.step-sub {
  display: block;
  font-size: 12px;
  color: var(--text-muted);
}

/* Filter Bar & Accordion Controls */
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 0 0 14px;
}

.filter-pill {
  appearance: none;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  font-size: 12.5px;
  font-weight: 650;
  padding: 5px 12px;
  border-radius: 999px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.filter-pill:hover {
  border-color: var(--border-strong);
  color: var(--text);
}

.filter-pill.active {
  background: var(--accent);
  border-color: var(--accent);
  color: #FFFFFF;
}

.acc-controls {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin: -4px 0 12px;
}

/* Responsive */
@media (max-width: 1260px) {
  .toc { display: none; }
  .main-wrap { margin-right: 0; }
}

@media (max-width: 920px) {
  .mobile-bar { display: flex; }
  .sidebar { transform: translateX(-100%); }
  .sidebar.open { transform: translateX(0); }
  .scrim.open { display: block; }
  .main-wrap { margin-left: 0; }
  .content-container { padding: 22px 18px 64px; }
  .hero { padding: 22px 20px; }
  .pager, .dashboard-grid, .lesson-cards { grid-template-columns: 1fr; }
  .kpi-strip, .step-strip { grid-template-columns: repeat(2, 1fr); }
}

/* Print Styles */
@media print {
  .sidebar, .toc, .mobile-bar, .read-progress, .copy-btn, .pager { display: none !important; }
  .main-wrap { margin: 0 !important; }
  .content-container { max-width: 100%; padding: 0; }
  body { background: #FFFFFF; color: #000000; }
  .hero, .diagram-card, .table-wrap, .checklist { box-shadow: none; break-inside: avoid; }
}
"""


JS = r"""
(function () {
  const htmlEl = document.documentElement;
  const savedTheme = localStorage.getItem('cs329z-theme');
  if (savedTheme === 'dark' || (!savedTheme && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
    htmlEl.setAttribute('data-theme', 'dark');
  }

  function updateThemeBtn() {
    const isDark = htmlEl.getAttribute('data-theme') === 'dark';
    document.querySelectorAll('[data-theme-toggle]').forEach(btn => {
      btn.textContent = isDark ? '☀ 浅色' : '☾ 深色';
    });
  }
  updateThemeBtn();

  document.querySelectorAll('[data-theme-toggle]').forEach(btn => {
    btn.addEventListener('click', () => {
      const next = htmlEl.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      htmlEl.setAttribute('data-theme', next);
      localStorage.setItem('cs329z-theme', next);
      updateThemeBtn();
    });
  });

  // Mobile sidebar drawer
  const sidebar = document.getElementById('sidebar');
  const scrim = document.getElementById('scrim');
  document.querySelectorAll('[data-menu-toggle]').forEach(btn => {
    btn.addEventListener('click', () => {
      sidebar.classList.toggle('open');
      scrim.classList.toggle('open');
    });
  });
  if (scrim) {
    scrim.addEventListener('click', () => {
      sidebar.classList.remove('open');
      scrim.classList.remove('open');
    });
  }

  // Reading progress bar
  const progressBar = document.getElementById('read-progress');
  function updateProgress() {
    const scrollTop = window.scrollY;
    const docHeight = document.documentElement.scrollHeight - window.innerHeight;
    const pct = docHeight > 0 ? Math.min(100, Math.max(0, (scrollTop / docHeight) * 100)) : 0;
    if (progressBar) progressBar.style.width = pct + '%';
  }
  window.addEventListener('scroll', updateProgress, { passive: true });
  updateProgress();

  // Persistent interactive checklists
  const cbs = Array.from(document.querySelectorAll('.study-cb'));
  const chip = document.getElementById('progress-chip');
  function refreshChecklistCounter() {
    if (!chip) return;
    if (cbs.length === 0) {
      chip.style.display = 'none';
      return;
    }
    const done = cbs.filter(c => c.checked).length;
    chip.textContent = `已完成 ${done} / ${cbs.length} 项`;
    chip.classList.toggle('done', done === cbs.length);
  }
  cbs.forEach(cb => {
    const key = 'cs329z-cb-' + cb.dataset.cbId;
    cb.checked = localStorage.getItem(key) === '1';
    cb.addEventListener('change', () => {
      localStorage.setItem(key, cb.checked ? '1' : '0');
      refreshChecklistCounter();
    });
  });
  refreshChecklistCounter();

  // Copy code buttons
  document.querySelectorAll('.copy-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      const target = document.getElementById(btn.dataset.copyTarget);
      if (!target) return;
      try {
        await navigator.clipboard.writeText(target.textContent);
        const orig = btn.textContent;
        btn.textContent = '已复制 ✓';
        setTimeout(() => { btn.textContent = orig; }, 1600);
      } catch (_) {
        btn.textContent = '请手动复制';
      }
    });
  });

  // Right TOC ScrollSpy
  const tocLinks = Array.from(document.querySelectorAll('.toc-link'));
  const headings = tocLinks.map(l => document.getElementById(l.getAttribute('href').slice(1))).filter(Boolean);
  if (headings.length > 0 && 'IntersectionObserver' in window) {
    const obs = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          tocLinks.forEach(l => l.classList.toggle('active', l.getAttribute('href') === '#' + entry.target.id));
        }
      });
    }, { rootMargin: '-12% 0px -75% 0px' });
    headings.forEach(h => obs.observe(h));
    if (tocLinks[0]) tocLinks[0].classList.add('active');
  }

  // Overview page: sync L01-L03 completion chips + accordion controls + syllabus filter
  document.querySelectorAll('[data-lesson-progress]').forEach(el => {
    const pid = el.dataset.lessonProgress;
    const total = parseInt(el.dataset.lessonTotal || '4', 10);
    let done = 0;
    for (let k = 1; k <= total; k++) {
      if (localStorage.getItem(`cs329z-cb-${pid}-cb-${k}`) === '1') done++;
    }
    el.textContent = done === total ? `✓ 已通关 (${done}/${total})` : `进度 ${done}/${total}`;
    el.classList.toggle('done', done === total);
  });

  const accAllOpen = document.getElementById('acc-expand-all');
  const accAllClose = document.getElementById('acc-collapse-all');
  if (accAllOpen) {
    accAllOpen.addEventListener('click', () => {
      document.querySelectorAll('.accordion').forEach(d => d.open = true);
    });
  }
  if (accAllClose) {
    accAllClose.addEventListener('click', () => {
      document.querySelectorAll('.accordion').forEach(d => d.open = false);
    });
  }

  // Syllabus table module filter (auto-mounted on the 19-lecture table)
  const syllabusTable = Array.from(document.querySelectorAll('.md-table')).find(t => {
    const firstTh = t.querySelector('thead th');
    return firstTh && firstTh.textContent.trim() === '讲次';
  });
  if (syllabusTable) {
    const rows = Array.from(syllabusTable.querySelectorAll('tbody tr'));
    const modules = ['全部', ...Array.from(new Set(rows.map(r => (r.cells[1]?.textContent || '').trim()).filter(Boolean)))];
    const bar = document.createElement('div');
    bar.className = 'filter-bar';
    modules.forEach((mod, idx) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'filter-pill' + (idx === 0 ? ' active' : '');
      const count = idx === 0 ? rows.length : rows.filter(r => (r.cells[1]?.textContent || '').trim() === mod).length;
      btn.textContent = `${mod} (${count})`;
      btn.addEventListener('click', () => {
        bar.querySelectorAll('.filter-pill').forEach(p => p.classList.remove('active'));
        btn.classList.add('active');
        rows.forEach(r => {
          const m = (r.cells[1]?.textContent || '').trim();
          r.style.display = (mod === '全部' || m === mod) ? '' : 'none';
        });
      });
      bar.appendChild(btn);
    });
    syllabusTable.parentElement.parentElement.insertBefore(bar, syllabusTable.parentElement);
  }

  // Render KaTeX math if CDN loaded (idempotent across DOMContentLoaded & load)
  function renderKatex() {
    if (window.__cs329zKatexDone || typeof renderMathInElement !== 'function') return;
    window.__cs329zKatexDone = true;
    renderMathInElement(document.getElementById('article'), {
      delimiters: [
        { left: '$$', right: '$$', display: true },
        { left: '$', right: '$', display: false }
      ],
      throwOnError: false
    });
  }
  window.addEventListener('DOMContentLoaded', renderKatex);
  window.addEventListener('load', renderKatex);
})();
"""


def build_page(idx: int) -> None:
    page = PAGES[idx]
    rel_root = page["rel_root"]
    md_text = page["src"].read_text(encoding="utf-8")

    renderer = MarkdownRenderer(page["id"])
    body_html = renderer.render(md_text)

    # Sidebar Navigation
    nav_items = []
    for p in PAGES:
        href = rel_root + ("index.html" if p["id"] == "overview" else f'{p["out"].parent.name}/{p["out"].name}')
        active = " active" if p["id"] == page["id"] else ""
        nav_items.append(
            f'<li><a class="nav-link{active}" href="{href}">'
            f'<span class="nav-badge">{html.escape(p["short_num"])}</span>'
            f'<span class="nav-meta">'
            f'<span class="nav-name">{html.escape(p["nav_label"])}</span>'
            f'<span class="nav-desc">{html.escape(p["nav_sub"])}</span>'
            f"</span></a></li>"
        )

    # Right TOC
    toc_items = [
        f'<li><a class="toc-link lvl-{lvl}" href="#{hid}">{html.escape(title)}</a></li>'
        for lvl, hid, title in renderer.toc
    ]

    # Hero Actions
    action_html = []
    for label, url, style in page["hero_actions"]:
        cls = "btn btn-primary" if style == "primary" else "btn btn-ghost"
        action_html.append(
            f'<a class="{cls}" href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">'
            f'{html.escape(label)} <span aria-hidden="true">↗</span></a>'
        )

    # Prev / Next Pager
    pager_cards = []
    if idx > 0:
        prev_p = PAGES[idx - 1]
        prev_href = rel_root + ("index.html" if prev_p["id"] == "overview" else f'{prev_p["out"].parent.name}/{prev_p["out"].name}')
        pager_cards.append(
            f'<a class="pager-card prev" href="{prev_href}">'
            f'<span class="pager-dir">← 上一节</span>'
            f'<span class="pager-title">{html.escape(prev_p["nav_label"])}</span></a>'
        )
    else:
        pager_cards.append("<div></div>")

    if idx + 1 < len(PAGES):
        next_p = PAGES[idx + 1]
        next_href = rel_root + (f'{next_p["out"].parent.name}/{next_p["out"].name}')
        pager_cards.append(
            f'<a class="pager-card next" href="{next_href}">'
            f'<span class="pager-dir">下一节 →</span>'
            f'<span class="pager-title">{html.escape(next_p["nav_label"])}</span></a>'
        )
    else:
        pager_cards.append("<div></div>")

    # Overview-only executive dashboard widgets (3 Pillars + Quick-Start Lesson Cards + Grading Bar)
    overview_widgets = ""
    if page["id"] == "overview":
        overview_widgets = """
        <section class="dashboard-grid" aria-label="课程三大核心支柱">
          <div class="pillar-card">
            <span class="pillar-num">PILLAR 01 · SYSTEM</span>
            <h3>系统与编排</h3>
            <p>先禁用框架从零手写 RAG / MCP / Agent Loop（HW1），再掌握 DSPy / LangGraph、记忆与多智能体边界。</p>
          </div>
          <div class="pillar-card">
            <span class="pillar-num">PILLAR 02 · DATA</span>
            <h3>数据与优化</h3>
            <p>用 Traces、合成数据（SWE-smith）与数据飞轮驱动迭代，并用 GEPA / GRPO 优化 Prompt 与模型权重。</p>
          </div>
          <div class="pillar-card">
            <span class="pillar-num">PILLAR 03 · EVALS</span>
            <h3>严谨评测与安全</h3>
            <p>用 4 元组基准、Harbor 容器（HW2）、LLM-as-Judge 与成本帕累托替代“跑通 1 个 Demo”。</p>
          </div>
        </section>

        <section class="quickstart-section" aria-label="分讲详解快速入口">
          <div class="section-kicker">
            <span>⚡ 立刻开始学习（已精制分讲指南）</span>
            <span>点击进入每讲详细路线与自测</span>
          </div>
          <div class="lesson-cards">
            <a class="lesson-card" href="L01/L01_STUDY_GUIDE.html">
              <div class="lesson-card-top">
                <span class="lesson-tag">L01</span>
                <span class="lesson-time">⏱ 3–5 小时</span>
              </div>
              <h3>Intro to Agentic Systems</h3>
              <p>厘清 Workflow vs. Agent 边界、拆解五大组件与 ReAct 循环，看清五大开放难题。</p>
              <div class="lesson-card-foot">
                <span class="lesson-status" data-lesson-progress="l01" data-lesson-total="4">进度 0/4</span>
                <span>进入学习 →</span>
              </div>
            </a>

            <a class="lesson-card" href="L02/L02_STUDY_GUIDE.html">
              <div class="lesson-card-top">
                <span class="lesson-tag">L02</span>
                <span class="lesson-time">⏱ 4–6 小时</span>
              </div>
              <h3>LLMs for Builders</h3>
              <p>吃透 Softmax/Linear Attention、RLVR、KV Cache 保缓存铁律与 Context Engineering。</p>
              <div class="lesson-card-foot">
                <span class="lesson-status" data-lesson-progress="l02" data-lesson-total="4">进度 0/4</span>
                <span>进入学习 →</span>
              </div>
            </a>

            <a class="lesson-card" href="L03/L03_STUDY_GUIDE.html">
              <div class="lesson-card-top">
                <span class="lesson-tag">L03</span>
                <span class="lesson-time">⏱ 4–6 小时</span>
              </div>
              <h3>RAG + Agents</h3>
              <p>掌握切块/Contextual/HNSW、手写 BM25 &amp; RRF、ColBERT、Agentic RAG 与 9 大故障排错。</p>
              <div class="lesson-card-foot">
                <span class="lesson-status" data-lesson-progress="l03" data-lesson-total="4">进度 0/4</span>
                <span>进入学习 →</span>
              </div>
            </a>
          </div>
        </section>

        <section class="grade-card" aria-label="官方考核权重分布">
          <div class="section-kicker" style="margin-bottom:0">
            <span>📊 Stanford 官方考核权重（无笔试，重实战与评测）</span>
            <span>Results 评测占大项目报告一半分数</span>
          </div>
          <div class="grade-bar" role="img" aria-label="Project 40%, Peer Review 20%, HW 15%, Quizzes 15%, Paper Video 10%">
            <div style="width:40%;background:#8C1515" title="Course Project 40%"></div>
            <div style="width:20%;background:#C2410C" title="Peer Review 20%"></div>
            <div style="width:15%;background:#D97706" title="HW1 + HW2 15%"></div>
            <div style="width:15%;background:#0F766E" title="HW Quizzes 15%"></div>
            <div style="width:10%;background:#4F46E5" title="Paper Video 10%"></div>
          </div>
          <div class="grade-legend">
            <span class="grade-item"><span class="grade-dot" style="background:#8C1515"></span><strong>Project 40%</strong></span>
            <span class="grade-item"><span class="grade-dot" style="background:#C2410C"></span>Peer Review 20%</span>
            <span class="grade-item"><span class="grade-dot" style="background:#D97706"></span>HW1 + HW2 15%</span>
            <span class="grade-item"><span class="grade-dot" style="background:#0F766E"></span>闭卷口试 Quiz 15%</span>
            <span class="grade-item"><span class="grade-dot" style="background:#4F46E5"></span>Paper Video 10%</span>
          </div>
        </section>
"""
        # Add expand/collapse buttons right before the first accordion in overview
        body_html = body_html.replace(
            '<details class="accordion"',
            '<div class="acc-controls">'
            '<button type="button" class="filter-pill" id="acc-expand-all">展开全部阶段</button>'
            '<button type="button" class="filter-pill" id="acc-collapse-all">收起全部阶段</button>'
            '</div>\n<details class="accordion"',
            1,
        )
    elif "takeaways" in page:
        kpi_cards = "".join(
            f'<div class="kpi-box"><span class="kpi-label">{html.escape(k)}</span>'
            f'<span class="kpi-value">{html.escape(v)}</span></div>'
            for k, v in page["kpis"]
        )
        takeaway_cards = "".join(
            f'<div class="pillar-card"><span class="pillar-num">{html.escape(tag)}</span>'
            f'<h3>{html.escape(title)}</h3><p>{html.escape(desc)}</p></div>'
            for tag, title, desc in page["takeaways"]
        )
        step_cards = "".join(
            f'<div class="step-box"><span class="step-time">{html.escape(t)}</span>'
            f'<span class="step-title">{html.escape(title)}</span>'
            f'<span class="step-sub">{html.escape(sub)}</span></div>'
            for t, title, sub in page["steps"]
        )
        overview_widgets = f"""
        <section class="kpi-strip" aria-label="本讲关键信息">{kpi_cards}</section>

        <div class="section-kicker">
          <span>🎯 本讲 3 大核心重点（3 秒抓主线）</span>
          <span>掌握这三块即打通本讲</span>
        </div>
        <section class="dashboard-grid" aria-label="本讲核心重点">{takeaway_cards}</section>

        <div class="section-kicker">
          <span>⚡ 推荐 4 步学习节奏</span>
          <span>按顺序推进，不卡顿</span>
        </div>
        <section class="step-strip" aria-label="四步学习路线">{step_cards}</section>
"""
        if body_html.count('<details class="accordion"') >= 2:
            # Place expand/collapse right before the Deliverables accordions (first accordion containing 必做)
            target_marker = '<details class="accordion" open>'
            if target_marker in body_html:
                body_html = body_html.replace(
                    target_marker,
                    '<div class="acc-controls">'
                    '<button type="button" class="filter-pill" id="acc-expand-all">展开全部任务卡</button>'
                    '<button type="button" class="filter-pill" id="acc-collapse-all">收起全部任务卡</button>'
                    '</div>\n' + target_marker,
                    1,
                )

    full_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(page["hero_title"])} | Stanford CS329Z</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css" crossorigin="anonymous">
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js" crossorigin="anonymous"></script>
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js" crossorigin="anonymous"></script>
  <style>{CSS}</style>
</head>
<body>
  <div class="read-progress" id="read-progress"></div>

  <header class="mobile-bar">
    <button type="button" class="mobile-menu-btn" data-menu-toggle>☰ 目录导航</button>
    <strong>Stanford CS329Z</strong>
    <button type="button" class="mobile-menu-btn" data-theme-toggle>☾ 深色</button>
  </header>
  <div class="scrim" id="scrim"></div>

  <div class="layout">
    <aside class="sidebar" id="sidebar" aria-label="课程导航">
      <div class="brand">
        <span class="brand-pill">Stanford · Fall 2026</span>
        <h2 class="brand-title">CS329Z 学习手册</h2>
        <p class="brand-sub">Engineering AI Agents</p>
      </div>

      <div class="nav-scroll">
        <div class="nav-section-label">学习指南</div>
        <ul class="nav-list">
          {"".join(nav_items)}
        </ul>

        <div class="nav-section-label">官方入口</div>
        <ul class="nav-quick-links">
          <li><a href="https://cs329z.stanford.edu/" target="_blank" rel="noopener noreferrer">课程官网<span>↗</span></a></li>
          <li><a href="https://github.com/cs329z/assignment1-harness" target="_blank" rel="noopener noreferrer">HW1 · Agent Harness<span>↗</span></a></li>
          <li><a href="https://github.com/cs329z/assignment2-harness" target="_blank" rel="noopener noreferrer">HW2 · Agent Evals<span>↗</span></a></li>
          <li><a href="https://github.com/cs329z/lecture5-frameworks" target="_blank" rel="noopener noreferrer">L05 · Frameworks 代码<span>↗</span></a></li>
          <li><a href="https://cs329z.stanford.edu/paper-videos.html" target="_blank" rel="noopener noreferrer">学生 Paper Videos<span>↗</span></a></li>
        </ul>
      </div>

      <div class="sidebar-footer">
        <button type="button" class="tool-btn" data-theme-toggle>☾ 深色</button>
        <button type="button" class="tool-btn" onclick="window.print()">⎙ 打印 PDF</button>
      </div>
    </aside>

    <main class="main-wrap">
      <div class="content-container">
        <section class="hero">
          <div class="hero-top">
            <span class="hero-badge">{html.escape(page["badge"])}</span>
            <span class="progress-chip" id="progress-chip">已完成 0 项</span>
          </div>
          <h1>{html.escape(page["hero_title"])}</h1>
          <p class="hero-desc">{html.escape(page["hero_desc"])}</p>
          <div class="hero-actions">
            {"".join(action_html)}
          </div>
        </section>

        {overview_widgets}

        <article class="article" id="article">
          {body_html}
        </article>

        <nav class="pager" aria-label="章节翻页">
          {"".join(pager_cards)}
        </nav>
      </div>
    </main>

    <aside class="toc" aria-label="本页目录">
      <div class="toc-title">本页目录</div>
      <ul class="toc-list">
        {"".join(toc_items)}
      </ul>
    </aside>
  </div>

  <script>{JS}</script>
</body>
</html>
"""
    page["out"].write_text(full_html, encoding="utf-8")
    print(f"Built {page['out'].relative_to(ROOT)} ({len(full_html):,} bytes, {len(renderer.toc)} TOC entries, {renderer.checkbox_idx} checklists)")


def main() -> None:
    for idx in range(len(PAGES)):
        build_page(idx)


if __name__ == "__main__":
    main()
