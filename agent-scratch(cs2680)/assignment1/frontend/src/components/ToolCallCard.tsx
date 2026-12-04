/**
 * 工具调用卡片组件（ToolCallCard）—— Apple Instruments 风格的克制折叠行。
 *
 * 设计要点：
 * 1. 默认单行紧凑呈现（工具名 + 参数摘要 + 状态图标），点击展开 Input / Output；
 * 2. 报错时使用语义红色细边框并自动展开，方便立刻排查；
 * 3. Subagent 内部步骤通过左侧细竖线（轨迹导轨）递归缩进，层级一眼清晰。
 */

import { useState, type ReactNode } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  GitBranch,
  Loader2,
  XCircle,
} from "lucide-react";
import { summarizeToolInput } from "../parser";
import type { TimelineItem, ToolCallItem } from "../types";

interface ToolCallCardProps {
  card: ToolCallItem;
  renderChildren: (items: TimelineItem[]) => ReactNode;
}

export function ToolCallCard({ card, renderChildren }: ToolCallCardProps) {
  const hasChildren = card.children.length > 0;
  const isSubagent =
    hasChildren || card.name === "Task" || card.name === "Agent";

  const [showDetail, setShowDetail] = useState<boolean>(card.isError);
  const [showChildren, setShowChildren] = useState<boolean>(true);

  const summary = summarizeToolInput(card.name, card.input);

  return (
    <div
      id={card.id}
      className="rounded-xl border transition"
      style={{
        background: card.isError ? "var(--signal-red-soft)" : "var(--bg-elevated)",
        borderColor: card.isError
          ? "color-mix(in srgb, var(--signal-red) 35%, transparent)"
          : "var(--separator)",
      }}
    >
      {/* 卡片头部：单行紧凑展示，最小点击高度 36px 符合 macOS 舒适点击区 */}
      <button
        type="button"
        onClick={() => setShowDetail((v) => !v)}
        className="flex min-h-[38px] w-full items-center justify-between gap-2.5 rounded-xl px-3 py-2 text-left transition cursor-pointer"
        onMouseEnter={(e) => {
          if (!card.isError) e.currentTarget.style.background = "var(--bg-hover)";
        }}
        onMouseLeave={(e) => {
          if (!card.isError) e.currentTarget.style.background = "transparent";
        }}
      >
        <div className="flex min-w-0 items-center gap-2">
          {showDetail ? (
            <ChevronDown
              className="h-3.5 w-3.5 shrink-0"
              style={{ color: "var(--label-tertiary)" }}
            />
          ) : (
            <ChevronRight
              className="h-3.5 w-3.5 shrink-0"
              style={{ color: "var(--label-tertiary)" }}
            />
          )}

          {/* 状态指示图标（形状 + 语义色） */}
          {card.status === "running" && (
            <Loader2
              className="h-3.5 w-3.5 shrink-0 animate-spin"
              style={{ color: "var(--accent)" }}
            />
          )}
          {card.status === "success" && (
            <CheckCircle2
              className="h-3.5 w-3.5 shrink-0"
              style={{ color: "var(--signal-green)" }}
            />
          )}
          {card.status === "error" && (
            <XCircle
              className="h-3.5 w-3.5 shrink-0"
              style={{ color: "var(--signal-red)" }}
            />
          )}

          {/* 工具名 */}
          <span
            className="inline-flex shrink-0 items-center gap-1 font-mono-apple text-[12.5px] font-semibold"
            style={{ color: "var(--label-primary)" }}
          >
            {isSubagent && (
              <GitBranch
                className="h-3.5 w-3.5"
                style={{ color: "var(--accent)" }}
              />
            )}
            {card.name}
          </span>

          {/* 参数摘要 */}
          <span
            className="truncate font-mono-apple text-[12px]"
            style={{ color: "var(--label-tertiary)" }}
          >
            {summary}
          </span>
        </div>

        {/* 右侧 Subagent 步骤数 */}
        {hasChildren && (
          <span
            className="shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium tabular-nums"
            style={{
              background: "var(--accent-soft)",
              color: "var(--accent)",
            }}
          >
            Subagent · {card.children.length}
          </span>
        )}
      </button>

      {/* 展开详情区：Input JSON 与 Output 结果 */}
      {showDetail && (
        <div
          className="space-y-3 border-t px-3.5 py-3 text-[12px]"
          style={{ borderColor: "var(--separator)" }}
        >
          <div>
            <div
              className="mb-1.5 text-[11px] font-medium"
              style={{ color: "var(--label-tertiary)" }}
            >
              输入参数
            </div>
            <pre
              className="max-h-56 overflow-auto rounded-lg border p-2.5 font-mono-apple text-[12px] leading-relaxed"
              style={{
                background: "var(--bg-code)",
                borderColor: "var(--separator)",
                color: "var(--label-secondary)",
              }}
            >
              {JSON.stringify(card.input, null, 2)}
            </pre>
          </div>

          {card.result !== undefined && (
            <div>
              <div
                className="mb-1.5 text-[11px] font-medium"
                style={{
                  color: card.isError
                    ? "var(--signal-red)"
                    : "var(--label-tertiary)",
                }}
              >
                {card.isError ? "错误输出" : "执行结果"}
              </div>
              <pre
                className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg border p-2.5 font-mono-apple text-[12px] leading-relaxed"
                style={{
                  background: "var(--bg-code)",
                  borderColor: card.isError
                    ? "color-mix(in srgb, var(--signal-red) 35%, transparent)"
                    : "var(--separator)",
                  color: card.isError
                    ? "var(--signal-red)"
                    : "var(--label-secondary)",
                }}
              >
                {card.result || "(空输出)"}
              </pre>
            </div>
          )}
        </div>
      )}

      {/* Subagent 递归嵌套子树（以克制的左侧导轨区分层级） */}
      {hasChildren && (
        <div
          className="border-t px-3.5 py-2.5"
          style={{ borderColor: "var(--separator)" }}
        >
          <button
            type="button"
            onClick={() => setShowChildren((v) => !v)}
            className="mb-2 inline-flex items-center gap-1 text-[12px] font-medium transition cursor-pointer"
            style={{ color: "var(--accent)" }}
          >
            {showChildren ? (
              <ChevronDown className="h-3.5 w-3.5" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" />
            )}
            <span>
              {showChildren ? "收起" : "展开"} Subagent 内部轨迹（
              {card.children.length} 条）
            </span>
          </button>

          {showChildren && (
            <div
              className="space-y-2.5 border-l-2 pl-3.5"
              style={{ borderColor: "var(--separator-strong)" }}
            >
              {renderChildren(card.children)}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
