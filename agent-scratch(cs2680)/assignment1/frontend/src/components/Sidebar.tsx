/**
 * 左侧 macOS 风格导航栏（Sidebar）：
 * - 上半区：新建观测会话（主强调按钮）+ 历史会话列表
 * - 中间分隔条：支持鼠标上下拖拽，自由调节“历史会话”与“调用大纲”高度（自动记忆）
 * - 下半区：当前会话的调用大纲（Outline），点击平滑定位到主时间线对应节点
 */

import { useEffect, useRef, useState } from "react";
import {
  GitBranch,
  MessageSquare,
  Plus,
  RefreshCw,
  Wrench,
} from "lucide-react";
import type { OutlineEntry, SessionSummary } from "../types";

interface SidebarProps {
  sessions: SessionSummary[];
  activeSessionId: string | null;
  outline: OutlineEntry[];
  onNewSession: () => void;
  onSelectSession: (sessionId: string) => void;
  onRefreshSessions: () => void;
}

const OUTLINE_HEIGHT_KEY = "mads_lens_outline_height";
const DEFAULT_OUTLINE_HEIGHT = 360;
const MIN_OUTLINE_HEIGHT = 140;
const MIN_SESSIONS_HEIGHT = 120;

function formatTime(ts: number): string {
  const d = new Date(ts * 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(d.getMonth() + 1)}/${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function Sidebar({
  sessions,
  activeSessionId,
  outline,
  onNewSession,
  onSelectSession,
  onRefreshSessions,
}: SidebarProps) {
  const asideRef = useRef<HTMLElement | null>(null);

  const [outlineHeight, setOutlineHeight] = useState<number>(() => {
    const saved = Number(localStorage.getItem(OUTLINE_HEIGHT_KEY));
    return Number.isFinite(saved) && saved >= MIN_OUTLINE_HEIGHT
      ? saved
      : DEFAULT_OUTLINE_HEIGHT;
  });
  const [isDragging, setIsDragging] = useState(false);

  // 拖拽调节高度（全局监听 mousemove / mouseup，确保顺滑不丢帧）
  useEffect(() => {
    if (!isDragging) return;

    const handleMouseMove = (e: MouseEvent) => {
      const aside = asideRef.current;
      if (!aside) return;
      const rect = aside.getBoundingClientRect();
      const rawHeight = rect.bottom - e.clientY;
      const maxHeight = Math.max(
        MIN_OUTLINE_HEIGHT,
        rect.height - 64 - MIN_SESSIONS_HEIGHT,
      );
      setOutlineHeight(
        Math.min(Math.max(rawHeight, MIN_OUTLINE_HEIGHT), maxHeight),
      );
    };

    const handleMouseUp = () => setIsDragging(false);

    document.body.style.userSelect = "none";
    document.body.style.cursor = "row-resize";
    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);

    return () => {
      document.body.style.userSelect = "";
      document.body.style.cursor = "";
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, [isDragging]);

  useEffect(() => {
    localStorage.setItem(OUTLINE_HEIGHT_KEY, String(Math.round(outlineHeight)));
  }, [outlineHeight]);

  const handleJump = (id: string) => {
    const el = document.getElementById(id);
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  return (
    <aside
      ref={asideRef}
      className="flex w-[272px] shrink-0 flex-col border-r select-none"
      style={{
        background: "var(--bg-sidebar)",
        borderColor: "var(--separator)",
      }}
    >
      {/* 顶部唯一的主操作按钮（macOS 风格：全侧边栏仅此一处使用强调色背景） */}
      <div className="p-3 pb-2">
        <button
          type="button"
          onClick={onNewSession}
          className="flex h-8 w-full items-center justify-center gap-1.5 rounded-lg text-[13px] font-medium text-white transition cursor-pointer"
          style={{ background: "var(--accent)" }}
          onMouseEnter={(e) => (e.currentTarget.style.background = "var(--accent-hover)")}
          onMouseLeave={(e) => (e.currentTarget.style.background = "var(--accent)")}
        >
          <Plus className="h-3.5 w-3.5" />
          <span>新建观测会话</span>
        </button>
      </div>

      {/* 上半区：历史会话列表 */}
      <div className="flex min-h-0 flex-1 flex-col">
        <div
          className="flex items-center justify-between px-3.5 py-2 text-[11px] font-semibold tracking-wide"
          style={{ color: "var(--label-tertiary)" }}
        >
          <span>历史会话 · {sessions.length}</span>
          <button
            type="button"
            onClick={onRefreshSessions}
            aria-label="刷新历史会话"
            title="刷新历史会话"
            className="flex h-6 w-6 items-center justify-center rounded-md transition cursor-pointer"
            style={{ color: "var(--label-tertiary)" }}
            onMouseEnter={(e) => (e.currentTarget.style.background = "var(--bg-hover)")}
            onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
          >
            <RefreshCw className="h-3 w-3" />
          </button>
        </div>

        <div className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-2">
          {sessions.length === 0 ? (
            <p
              className="px-3 py-6 text-center text-[12px]"
              style={{ color: "var(--label-tertiary)" }}
            >
              暂无历史会话
            </p>
          ) : (
            sessions.map((s) => {
              const isActive = s.session_id === activeSessionId;
              return (
                <button
                  key={s.session_id}
                  type="button"
                  onClick={() => onSelectSession(s.session_id)}
                  className="w-full rounded-lg px-2.5 py-2 text-left transition cursor-pointer"
                  style={{
                    background: isActive ? "var(--accent-soft)" : "transparent",
                  }}
                  onMouseEnter={(e) => {
                    if (!isActive) e.currentTarget.style.background = "var(--bg-hover)";
                  }}
                  onMouseLeave={(e) => {
                    if (!isActive) e.currentTarget.style.background = "transparent";
                  }}
                >
                  <div
                    className="truncate text-[13px] font-medium"
                    style={{
                      color: isActive ? "var(--accent)" : "var(--label-primary)",
                    }}
                  >
                    {s.prompt_preview || `Session ${s.session_id.slice(0, 8)}`}
                  </div>
                  <div
                    className="mt-0.5 flex items-center justify-between text-[11px] tabular-nums"
                    style={{ color: "var(--label-tertiary)" }}
                  >
                    <span>{formatTime(s.updated_at)}</span>
                    <span className="font-mono-apple">
                      {s.event_count} 条
                      {s.total_cost_usd !== null
                        ? ` · $${s.total_cost_usd.toFixed(3)}`
                        : ""}
                    </span>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>

      {/* 可上下拖拽的细腻分隔把手 */}
      <div
        role="separator"
        aria-orientation="horizontal"
        title="按住上下拖动调整调用大纲高度"
        onMouseDown={() => setIsDragging(true)}
        className="group flex h-3 shrink-0 cursor-row-resize items-center justify-center border-y transition"
        style={{
          borderColor: isDragging ? "var(--accent)" : "var(--separator)",
          background: isDragging ? "var(--accent-soft)" : "transparent",
        }}
      >
        <div
          className="h-[3px] w-9 rounded-full transition"
          style={{
            background: isDragging ? "var(--accent)" : "var(--separator-strong)",
          }}
        />
      </div>

      {/* 下半区：当前会话的调用大纲（高度可拖拽调整） */}
      <div
        style={{ height: `${outlineHeight}px` }}
        className="flex shrink-0 flex-col"
      >
        <div
          className="flex items-center justify-between px-3.5 py-2 text-[11px] font-semibold tracking-wide"
          style={{ color: "var(--label-tertiary)" }}
        >
          <span>调用大纲 · {outline.length}</span>
        </div>

        <div className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-2">
          {outline.length === 0 ? (
            <p
              className="px-3 py-6 text-center text-[12px]"
              style={{ color: "var(--label-tertiary)" }}
            >
              发送任务后将在此生成轨迹大纲
            </p>
          ) : (
            outline.map((entry, i) => (
              <button
                key={entry.id}
                type="button"
                onClick={() => handleJump(entry.id)}
                className="flex w-full items-start gap-2 rounded-lg px-2.5 py-1.5 text-left transition cursor-pointer"
                onMouseEnter={(e) => (e.currentTarget.style.background = "var(--bg-hover)")}
                onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
              >
                <span
                  className="mt-0.5 shrink-0"
                  style={{
                    color:
                      entry.kind === "user_prompt"
                        ? "var(--accent)"
                        : entry.status === "error"
                          ? "var(--signal-red)"
                          : "var(--label-tertiary)",
                  }}
                >
                  {entry.kind === "user_prompt" && (
                    <MessageSquare className="h-3.5 w-3.5" />
                  )}
                  {entry.kind === "subagent" && (
                    <GitBranch className="h-3.5 w-3.5" />
                  )}
                  {entry.kind === "tool_call" && (
                    <Wrench className="h-3.5 w-3.5" />
                  )}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-1.5">
                    <span
                      className="truncate text-[12.5px] font-medium"
                      style={{ color: "var(--label-primary)" }}
                    >
                      <span
                        className="mr-1 tabular-nums"
                        style={{ color: "var(--label-tertiary)" }}
                      >
                        {i + 1}.
                      </span>
                      {entry.label}
                    </span>
                    {entry.status === "error" && (
                      <span
                        className="shrink-0 rounded px-1 text-[10px] font-semibold"
                        style={{
                          background: "var(--signal-red-soft)",
                          color: "var(--signal-red)",
                        }}
                      >
                        失败
                      </span>
                    )}
                  </div>
                  {entry.sublabel && (
                    <div
                      className="truncate font-mono-apple text-[11px]"
                      style={{ color: "var(--label-tertiary)" }}
                    >
                      {entry.sublabel}
                    </div>
                  )}
                </div>
              </button>
            ))
          )}
        </div>
      </div>
    </aside>
  );
}
