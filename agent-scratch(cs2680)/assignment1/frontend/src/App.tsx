/**
 * Mads-Lens 主应用入口（App.tsx）。
 *
 * 【核心数据流（所有功能 100% 保持不变）】
 * 1. 所有从后端收到的事件原样存入 `events: RawEvent[]`；
 * 2. 通过 `useMemo(() => parseEvents(events), [events])` 实时派生轨迹树、统计与大纲；
 * 3. 新增 macOS 规范的侧边栏折叠状态（sidebarOpen），让大段轨迹阅读更专注。
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  cancelRun,
  createRun,
  fetchSessionEvents,
  fetchSessions,
  subscribeRunStream,
} from "./api";
import { MetricsBar } from "./components/MetricsBar";
import { PromptInput } from "./components/PromptInput";
import { Sidebar } from "./components/Sidebar";
import { Timeline } from "./components/Timeline";
import { parseEvents } from "./parser";
import type {
  PermissionMode,
  RawEvent,
  RunStatus,
  SessionSummary,
} from "./types";

const DEFAULT_CWD =
  "/Users/mars/Documents/code/project_code/easy-agent/agent-scratch(cs2680)/assignment1";
const CWD_STORAGE_KEY = "mads_lens_cwd";
const PERMISSION_STORAGE_KEY = "mads_lens_permission_mode";

export default function App() {
  const [events, setEvents] = useState<RawEvent[]>([]);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [status, setStatus] = useState<RunStatus>("idle");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState<boolean>(true);

  const [cwd, setCwd] = useState<string>(
    () => localStorage.getItem(CWD_STORAGE_KEY) || DEFAULT_CWD,
  );
  const [permissionMode, setPermissionMode] = useState<PermissionMode>(() => {
    const saved = localStorage.getItem(PERMISSION_STORAGE_KEY);
    if (
      saved === "default" ||
      saved === "acceptEdits" ||
      saved === "bypassPermissions"
    ) {
      return saved;
    }
    return "default";
  });

  const closeStreamRef = useRef<(() => void) | null>(null);
  const trace = useMemo(() => parseEvents(events), [events]);

  const loadSessions = useCallback(async () => {
    try {
      const list = await fetchSessions();
      setSessions(list);
    } catch (err) {
      console.error("加载历史会话失败:", err);
    }
  }, []);

  useEffect(() => {
    void loadSessions();
    return () => {
      closeStreamRef.current?.();
    };
  }, [loadSessions]);

  const handleCwdChange = (next: string) => {
    setCwd(next);
    localStorage.setItem(CWD_STORAGE_KEY, next);
  };

  const handlePermissionModeChange = (next: PermissionMode) => {
    setPermissionMode(next);
    localStorage.setItem(PERMISSION_STORAGE_KEY, next);
  };

  const handleNewSession = () => {
    closeStreamRef.current?.();
    closeStreamRef.current = null;
    setEvents([]);
    setActiveRunId(null);
    setSessionId(null);
    setStatus("idle");
  };

  const handleSelectSession = async (targetSessionId: string) => {
    closeStreamRef.current?.();
    closeStreamRef.current = null;
    setActiveRunId(null);

    try {
      const data = await fetchSessionEvents(targetSessionId);
      setEvents(data.events);
      setSessionId(targetSessionId);
      setStatus("completed");
    } catch (err) {
      setEvents([
        {
          type: "run_error",
          message: err instanceof Error ? err.message : "加载历史会话失败",
        },
      ]);
      setStatus("failed");
    }
  };

  const handleSend = async (prompt: string) => {
    closeStreamRef.current?.();
    closeStreamRef.current = null;

    if (!sessionId) {
      setEvents([]);
    }
    setStatus("running");

    try {
      const res = await createRun({
        prompt,
        cwd,
        session_id: sessionId,
        permission_mode: permissionMode,
      });
      setActiveRunId(res.run_id);

      closeStreamRef.current = subscribeRunStream(
        res.run_id,
        (evt) => {
          if (evt.session_id) {
            setSessionId(evt.session_id);
          }

          if (evt.type === "stream_end") {
            setStatus(evt.status ?? "completed");
            setActiveRunId(null);
            closeStreamRef.current = null;
            void loadSessions();
            return;
          }

          setEvents((prev) => [...prev, evt]);
        },
        () => {
          setStatus("failed");
          setActiveRunId(null);
          closeStreamRef.current = null;
          setEvents((prev) => [
            ...prev,
            {
              type: "run_error",
              message: "SSE 连接中断，请确认后端服务（localhost:8000）正在运行。",
            },
          ]);
        },
      );
    } catch (err) {
      setStatus("failed");
      setActiveRunId(null);
      setEvents((prev) => [
        ...prev,
        {
          type: "run_error",
          message: err instanceof Error ? err.message : "发起运行失败",
        },
      ]);
    }
  };

  const handleCancel = async () => {
    if (!activeRunId) return;
    try {
      await cancelRun(activeRunId);
      setStatus("cancelled");
    } catch (err) {
      console.error("中止运行失败:", err);
    }
  };

  return (
    <div
      className="flex h-screen flex-col"
      style={{
        background: "var(--bg-canvas)",
        color: "var(--label-primary)",
      }}
    >
      {/* 顶部 Liquid Glass 遥测工具栏 */}
      <MetricsBar
        status={status}
        sessionId={sessionId ?? trace.sessionId}
        model={trace.model}
        metrics={trace.metrics}
        sidebarOpen={sidebarOpen}
        onToggleSidebar={() => setSidebarOpen((v) => !v)}
      />

      {/* 下方分栏：可折叠左侧栏 + 右侧内容画布（含底部悬浮输入坞） */}
      <div className="flex min-h-0 flex-1">
        {sidebarOpen && (
          <Sidebar
            sessions={sessions}
            activeSessionId={sessionId}
            outline={trace.outline}
            onNewSession={handleNewSession}
            onSelectSession={handleSelectSession}
            onRefreshSessions={loadSessions}
          />
        )}

        <div className="relative flex min-w-0 flex-1 flex-col">
          <Timeline items={trace.rootItems} isRunning={status === "running"} />
          <PromptInput
            cwd={cwd}
            onCwdChange={handleCwdChange}
            permissionMode={permissionMode}
            onPermissionModeChange={handlePermissionModeChange}
            sessionId={sessionId}
            isRunning={status === "running"}
            onSend={handleSend}
            onCancel={handleCancel}
          />
        </div>
      </div>
    </div>
  );
}
