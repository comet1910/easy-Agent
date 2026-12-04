/**
 * 底部悬浮输入坞（PromptInput）—— Apple Liquid Glass 浮动功能层。
 *
 * 设计要点（遵循 liquid-glass.md & layout.md）：
 * 1. 悬浮在主时间线底部上方，滚动内容会从它下方柔和掠过；
 * 2. 顶部轻量化元信息行：工作目录（cwd）+ 权限模式选择器 + 会话续接标识；
 * 3. 主操作按钮保持唯一突出（Apple Blue 发送 / 语义红 停止）。
 */

import { useState, type KeyboardEvent } from "react";
import {
  ArrowUp,
  FolderOpen,
  Shield,
  ShieldAlert,
  Square,
} from "lucide-react";
import type { PermissionMode } from "../types";

interface PromptInputProps {
  cwd: string;
  onCwdChange: (next: string) => void;
  permissionMode: PermissionMode;
  onPermissionModeChange: (next: PermissionMode) => void;
  sessionId: string | null;
  isRunning: boolean;
  onSend: (prompt: string) => void;
  onCancel: () => void;
}

export function PromptInput({
  cwd,
  onCwdChange,
  permissionMode,
  onPermissionModeChange,
  sessionId,
  isRunning,
  onSend,
  onCancel,
}: PromptInputProps) {
  const [prompt, setPrompt] = useState("");

  const handleSubmit = () => {
    const trimmed = prompt.trim();
    if (!trimmed || !cwd.trim() || isRunning) return;
    onSend(trimmed);
    setPrompt("");
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      handleSubmit();
    }
  };

  const isBypass = permissionMode === "bypassPermissions";

  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-0 z-20 px-6 pb-4 pt-2">
      <div
        className="apple-glass pointer-events-auto mx-auto max-w-3xl rounded-2xl border p-2.5"
        style={{
          borderColor: "var(--separator-strong)",
          boxShadow: "var(--shadow-float)",
        }}
      >
        {/* 输入框主体 + 右下角主操作按钮 */}
        <div className="flex items-end gap-2 px-1.5 pt-0.5">
          <textarea
            rows={2}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={isRunning}
            placeholder={
              sessionId
                ? "继续追问（--resume 保持上下文）…  ⌘ + Enter 发送"
                : "输入任务提示词，例如：读取 backend/main.py 并分析接口设计…  ⌘ + Enter 发送"
            }
            className="flex-1 resize-none bg-transparent py-1 text-[14px] leading-relaxed outline-none disabled:opacity-50"
            style={{ color: "var(--label-primary)" }}
          />

          {isRunning ? (
            <button
              type="button"
              onClick={onCancel}
              aria-label="停止运行"
              title="停止运行"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-white transition cursor-pointer"
              style={{ background: "var(--signal-red)" }}
            >
              <Square className="h-3.5 w-3.5 fill-current" />
            </button>
          ) : (
            <button
              type="button"
              onClick={handleSubmit}
              disabled={!prompt.trim() || !cwd.trim()}
              aria-label="发送提示词"
              title="发送（⌘ + Enter）"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-white transition cursor-pointer disabled:cursor-not-allowed disabled:opacity-30"
              style={{ background: "var(--accent)" }}
            >
              <ArrowUp className="h-4 w-4 stroke-[2.25]" />
            </button>
          )}
        </div>

        {/* 底部紧凑控制行：cwd + 权限模式 + 会话状态 */}
        <div
          className="mt-2 flex flex-wrap items-center gap-2 border-t pt-2 px-1 text-[11.5px]"
          style={{ borderColor: "var(--separator)" }}
        >
          {/* 工作目录 */}
          <div
            className="flex min-w-0 flex-1 items-center gap-1.5 rounded-lg px-2 py-1"
            style={{ background: "var(--bg-hover)" }}
          >
            <FolderOpen
              className="h-3.5 w-3.5 shrink-0"
              style={{ color: "var(--label-tertiary)" }}
            />
            <input
              type="text"
              value={cwd}
              onChange={(e) => onCwdChange(e.target.value)}
              disabled={isRunning}
              aria-label="目标工作目录"
              placeholder="/path/to/workspace"
              className="min-w-0 flex-1 bg-transparent font-mono-apple text-[11.5px] outline-none disabled:opacity-50"
              style={{ color: "var(--label-secondary)" }}
            />
          </div>

          {/* 权限模式选择器 */}
          <div
            title="无头模式工具授权策略"
            className="inline-flex shrink-0 items-center gap-1 rounded-lg px-2 py-1"
            style={{
              background: isBypass
                ? "var(--signal-orange-soft)"
                : "var(--bg-hover)",
              color: isBypass ? "var(--signal-orange)" : "var(--label-secondary)",
            }}
          >
            {isBypass ? (
              <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
            ) : (
              <Shield className="h-3.5 w-3.5 shrink-0" />
            )}
            <select
              value={permissionMode}
              onChange={(e) =>
                onPermissionModeChange(e.target.value as PermissionMode)
              }
              disabled={isRunning}
              aria-label="权限模式"
              className="bg-transparent text-[11.5px] font-medium outline-none cursor-pointer disabled:opacity-50"
            >
              <option value="default">默认安全 (default)</option>
              <option value="acceptEdits">允许编辑 (acceptEdits)</option>
              <option value="bypassPermissions">跳过全部授权 (bypass)</option>
            </select>
          </div>

          {/* 当前会话续接标记 */}
          <span
            className="shrink-0 rounded-lg px-2 py-1 font-medium"
            style={{
              background: sessionId ? "var(--accent-soft)" : "var(--bg-hover)",
              color: sessionId ? "var(--accent)" : "var(--label-tertiary)",
            }}
          >
            {sessionId ? `续接 ${sessionId.slice(0, 8)}` : "新会话"}
          </span>
        </div>
      </div>
    </div>
  );
}
