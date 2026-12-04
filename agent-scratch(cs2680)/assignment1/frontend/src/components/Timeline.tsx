/**
 * 主时间线组件（Timeline）—— 去除多余边框、让内容本身成为主角。
 *
 * Apple HIG 布局原则：
 * 1. 正文回复（Assistant）直接落在干净画布上，不再套重边框盒子；
 * 2. 用户提问采用轻盈的圆角表面区分角色；
 * 3. Thinking 思考过程采用极简折叠行，不抢视觉焦点；
 * 4. 底部预留足够留白（pb-36），让内容顺滑滚过底部悬浮的 Liquid Glass 输入坞。
 */

import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import type { TimelineItem } from "../types";
import { ToolCallCard } from "./ToolCallCard";

/** 极简折叠思考块（低饱和中性色，不抢主内容注意力） */
function ThinkingBlock({ text }: { text: string }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="text-[12.5px]">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex max-w-full items-center gap-1.5 rounded-lg px-2 py-1 text-left transition cursor-pointer"
        style={{ color: "var(--label-tertiary)" }}
        onMouseEnter={(e) => (e.currentTarget.style.background = "var(--bg-hover)")}
        onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
      >
        {open ? (
          <ChevronDown className="h-3.5 w-3.5 shrink-0" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 shrink-0" />
        )}
        <span className="shrink-0 font-medium">思考过程</span>
        {!open && (
          <span className="truncate opacity-75">{text.slice(0, 72)}</span>
        )}
      </button>

      {open && (
        <div
          className="mt-1.5 ml-2 border-l-2 pl-3.5 py-0.5 text-[12.5px] leading-relaxed whitespace-pre-wrap break-words"
          style={{
            borderColor: "var(--separator-strong)",
            color: "var(--label-secondary)",
          }}
        >
          {text}
        </div>
      )}
    </div>
  );
}

/** 递归渲染节点列表（主时间线与 Subagent 子树共用） */
function TimelineList({ items }: { items: TimelineItem[] }) {
  return (
    <>
      {items.map((item) => {
        if (item.kind === "user_prompt") {
          return (
            <div key={item.id} id={item.id} className="pt-2">
              <div
                className="rounded-2xl px-4 py-3"
                style={{ background: "var(--bg-user-bubble)" }}
              >
                <div className="whitespace-pre-wrap text-[14px] font-medium leading-relaxed">
                  {item.prompt}
                </div>
                {item.cwd && (
                  <div
                    className="mt-1.5 truncate font-mono-apple text-[11px]"
                    style={{ color: "var(--label-tertiary)" }}
                  >
                    {item.cwd}
                  </div>
                )}
              </div>
            </div>
          );
        }

        if (item.kind === "thinking") {
          return <ThinkingBlock key={item.id} text={item.text} />;
        }

        if (item.kind === "text") {
          return (
            <div key={item.id} className="px-1 py-1">
              <div className="markdown-body">
                <ReactMarkdown>{item.text}</ReactMarkdown>
              </div>
            </div>
          );
        }

        if (item.kind === "tool_call") {
          return (
            <ToolCallCard
              key={item.id}
              card={item}
              renderChildren={(children) => <TimelineList items={children} />}
            />
          );
        }

        if (item.kind === "permission_denied") {
          return (
            <div
              key={item.id}
              className="rounded-xl border px-4 py-3 text-[12.5px]"
              style={{
                background: "var(--signal-orange-soft)",
                borderColor: "color-mix(in srgb, var(--signal-orange) 35%, transparent)",
              }}
            >
              <div
                className="mb-2 flex items-center gap-2 font-semibold"
                style={{ color: "var(--signal-orange)" }}
              >
                <ShieldAlert className="h-4 w-4 shrink-0" />
                <span>
                  有 {item.denials.length} 次工具调用被当前权限策略拦截
                </span>
              </div>
              <ul className="space-y-1 font-mono-apple text-[11.5px]">
                {item.denials.map((d, i) => (
                  <li
                    key={d.tool_use_id || i}
                    className="rounded-lg px-2.5 py-1.5"
                    style={{ background: "var(--bg-code)" }}
                  >
                    <span
                      className="font-semibold"
                      style={{ color: "var(--signal-orange)" }}
                    >
                      {d.tool_name || "UnknownTool"}
                    </span>
                    {d.tool_input && (
                      <span
                        className="ml-2"
                        style={{ color: "var(--label-secondary)" }}
                      >
                        {JSON.stringify(d.tool_input).slice(0, 120)}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
              <p
                className="mt-2 text-[12px]"
                style={{ color: "var(--label-secondary)" }}
              >
                无头模式不会弹出终端授权框。如需执行 Bash 或写入命令，可在下方切换为{" "}
                <code className="font-mono-apple font-medium">bypassPermissions</code>{" "}
                或在目标目录配置{" "}
                <code className="font-mono-apple font-medium">
                  .claude/settings.local.json
                </code>
                。
              </p>
            </div>
          );
        }

        // item.kind === "error"
        return (
          <div
            key={item.id}
            className="flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-[12.5px]"
            style={{
              background: "var(--signal-red-soft)",
              borderColor: "color-mix(in srgb, var(--signal-red) 35%, transparent)",
              color: "var(--signal-red)",
            }}
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div className="min-w-0">
              <div className="font-semibold uppercase text-[11px]">
                {item.source}
              </div>
              <pre className="mt-0.5 whitespace-pre-wrap break-words font-mono-apple text-[12px]">
                {item.message}
              </pre>
            </div>
          </div>
        );
      })}
    </>
  );
}

interface TimelineProps {
  items: TimelineItem[];
  isRunning: boolean;
}

export function Timeline({ items, isRunning }: TimelineProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (isRunning) {
      bottomRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [items.length, isRunning]);

  if (items.length === 0) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center px-6 pb-32 text-center">
        <div
          className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border"
          style={{
            background: "var(--bg-elevated)",
            borderColor: "var(--separator)",
            color: "var(--accent)",
          }}
        >
          <Sparkles className="h-5 w-5" />
        </div>
        <h1 className="text-[17px] font-semibold tracking-tight">
          观察 Agent 的每一步思考与执行
        </h1>
        <p
          className="mt-1.5 max-w-md text-[13px] leading-relaxed"
          style={{ color: "var(--label-secondary)" }}
        >
          在下方输入任务并指定工作目录即可实时追踪工具调用、Subagent 分支与 Token 消耗，或从左侧打开历史会话离线回放。
        </p>
      </div>
    );
  }

  return (
    <main className="flex-1 overflow-y-auto px-6 pt-5 pb-40">
      <div className="mx-auto max-w-3xl space-y-3.5">
        <TimelineList items={items} />
        <div ref={bottomRef} />
      </div>
    </main>
  );
}
