/**
 * 顶部功能工具栏（MetricsBar）—— Apple macOS 风格的克制遥测栏。
 *
 * 设计原则（遵循 Apple HIG）：
 * 1. Liquid Glass 仅用于浮动功能层（apple-glass）；
 * 2. 提供侧边栏折叠开关（sidebars.md › Best practices）；
 * 3. 所有数字指标统一使用等宽数字（tabular-nums），流式跳动时不抖动；
 * 4. 色彩克制：单色图标为主，仅在运行状态点上使用语义信号色。
 */

import { useState } from "react";
import {
  Check,
  Copy,
  Loader2,
  PanelLeft,
} from "lucide-react";
import type { RunStatus, TraceMetrics } from "../types";

interface MetricsBarProps {
  status: RunStatus;
  sessionId: string | null;
  model: string | null;
  metrics: TraceMetrics;
  sidebarOpen: boolean;
  onToggleSidebar: () => void;
}

/** 把大数字格式化成紧凑易读格式（例如 109309 -> "109.3k"） */
function formatTokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`;
  return String(n);
}

const STATUS_META: Record<
  RunStatus,
  { label: string; dotColor: string; spinning?: boolean }
> = {
  idle: { label: "就绪", dotColor: "var(--label-tertiary)" },
  running: { label: "运行中", dotColor: "var(--accent)", spinning: true },
  completed: { label: "已完成", dotColor: "var(--signal-green)" },
  failed: { label: "失败", dotColor: "var(--signal-red)" },
  cancelled: { label: "已中止", dotColor: "var(--signal-orange)" },
};

export function MetricsBar({
  status,
  sessionId,
  model,
  metrics,
  sidebarOpen,
  onToggleSidebar,
}: MetricsBarProps) {
  const [copied, setCopied] = useState(false);
  const meta = STATUS_META[status];

  const totalInputAll =
    metrics.inputTokens + metrics.cacheReadTokens + metrics.cacheCreationTokens;
  const cacheHitRate =
    totalInputAll > 0
      ? Math.round((metrics.cacheReadTokens / totalInputAll) * 100)
      : 0;

  const handleCopySession = async () => {
    if (!sessionId) return;
    await navigator.clipboard.writeText(sessionId);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <header
      className="apple-glass sticky top-0 z-20 flex h-12 shrink-0 items-center justify-between gap-4 border-b px-3.5 text-[12.5px]"
      style={{ borderColor: "var(--separator)" }}
    >
      {/* 左侧：侧边栏开关 + 标题 + 状态指示 + 模型与 Session */}
      <div className="flex min-w-0 items-center gap-2.5">
        <button
          type="button"
          onClick={onToggleSidebar}
          aria-label={sidebarOpen ? "隐藏侧边栏" : "显示侧边栏"}
          title={sidebarOpen ? "隐藏侧边栏" : "显示侧边栏"}
          className="flex h-7 w-7 items-center justify-center rounded-md transition"
          style={{
            color: sidebarOpen ? "var(--label-primary)" : "var(--label-tertiary)",
          }}
          onMouseEnter={(e) => (e.currentTarget.style.background = "var(--bg-hover)")}
          onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
        >
          <PanelLeft className="h-4 w-4" />
        </button>

        <span className="font-semibold tracking-tight text-[13.5px]">
          Mads-Lens
        </span>

        <span
          className="h-3.5 w-px"
          style={{ background: "var(--separator-strong)" }}
        />

        {/* 状态指示：形状（圆点/转圈）+ 文案双重编码，不单靠颜色 */}
        <span
          className="inline-flex items-center gap-1.5 text-[12px] font-medium"
          style={{ color: "var(--label-secondary)" }}
        >
          {meta.spinning ? (
            <Loader2
              className="h-3 w-3 animate-spin"
              style={{ color: meta.dotColor }}
            />
          ) : (
            <span
              className="h-2 w-2 rounded-full"
              style={{ background: meta.dotColor }}
            />
          )}
          {meta.label}
        </span>

        {model && (
          <span
            className="hidden sm:inline-block truncate rounded-md px-2 py-0.5 font-mono-apple text-[11.5px]"
            style={{
              background: "var(--bg-hover)",
              color: "var(--label-secondary)",
            }}
          >
            {model}
          </span>
        )}

        {sessionId && (
          <button
            type="button"
            onClick={handleCopySession}
            title={`点击复制完整 Session ID: ${sessionId}`}
            className="hidden md:inline-flex items-center gap-1 rounded-md px-2 py-0.5 font-mono-apple text-[11.5px] transition"
            style={{ color: "var(--label-tertiary)" }}
            onMouseEnter={(e) => (e.currentTarget.style.background = "var(--bg-hover)")}
            onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
          >
            <span>{sessionId.slice(0, 8)}</span>
            {copied ? (
              <Check className="h-3 w-3" style={{ color: "var(--signal-green)" }} />
            ) : (
              <Copy className="h-3 w-3" />
            )}
          </button>
        )}
      </div>

      {/* 右侧：克制的单行仪器遥测数据（等宽数字，无花哨背景色块） */}
      <div
        className="flex shrink-0 items-center gap-4 tabular-nums text-[12px]"
        style={{ color: "var(--label-secondary)" }}
      >
        <div className="hidden sm:flex items-center gap-1" title="累计工具调用次数">
          <span style={{ color: "var(--label-tertiary)" }}>工具</span>
          <span className="font-medium" style={{ color: "var(--label-primary)" }}>
            {metrics.toolCallCount}
          </span>
        </div>

        <div className="flex items-center gap-1" title="累计执行耗时">
          <span style={{ color: "var(--label-tertiary)" }}>耗时</span>
          <span className="font-medium" style={{ color: "var(--label-primary)" }}>
            {(metrics.durationMs / 1000).toFixed(1)}s
          </span>
        </div>

        <div
          className="hidden md:flex items-center gap-1.5"
          title={`Input: ${metrics.inputTokens} | Output: ${metrics.outputTokens} | Cache Read: ${metrics.cacheReadTokens} | Cache Write: ${metrics.cacheCreationTokens}`}
        >
          <span style={{ color: "var(--label-tertiary)" }}>Token</span>
          <span className="font-mono-apple font-medium" style={{ color: "var(--label-primary)" }}>
            {formatTokens(totalInputAll)} / {formatTokens(metrics.outputTokens)}
          </span>
          {totalInputAll > 0 && (
            <span
              className="rounded px-1.5 py-0.5 text-[11px] font-medium"
              style={{
                background: "var(--signal-green-soft)",
                color: "var(--signal-green)",
              }}
            >
              缓存 {cacheHitRate}%
            </span>
          )}
        </div>

        <div
          className="flex items-center gap-1 font-mono-apple font-semibold"
          style={{ color: "var(--label-primary)" }}
          title="累计费用（美元）"
        >
          <span>${metrics.totalCostUsd.toFixed(4)}</span>
        </div>
      </div>
    </header>
  );
}
