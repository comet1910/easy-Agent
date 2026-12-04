/**
 * 后端 API 客户端封装（HTTP + SSE）。
 *
 * 注意：我们在 vite.config.ts 里配置了 `/api` 代理到 http://127.0.0.1:8000，
 * 所以这里所有请求都直接写 `/api/...`，开发时不会遇到跨域问题。
 */

import type { RawEvent, RunRequest, RunResponse, SessionSummary } from "./types";

/** 1. 发起一次新的 Agent 运行（POST /api/runs） */
export async function createRun(req: RunRequest): Promise<RunResponse> {
  const res = await fetch("/api/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });

  if (!res.ok) {
    // 尝试提取 FastAPI 返回的 detail 错误提示
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `启动运行失败 (HTTP ${res.status})`);
  }

  return res.json() as Promise<RunResponse>;
}

/**
 * 2. 通过浏览器原生 EventSource 订阅指定 run 的 SSE 实时事件流。
 *
 * @param runId    后端返回的运行 ID
 * @param onEvent  每收到一条 JSON 事件时的回调函数
 * @param onError  连接异常断开时的回调函数
 * @returns        一个清理函数，调用后立刻关闭 SSE 连接
 */
export function subscribeRunStream(
  runId: string,
  onEvent: (event: RawEvent) => void,
  onError?: (err: Event) => void,
): () => void {
  const es = new EventSource(`/api/runs/${encodeURIComponent(runId)}/stream`);

  es.onmessage = (msg) => {
    try {
      const evt = JSON.parse(msg.data) as RawEvent;
      onEvent(evt);

      // 【关键防坑】收到后端发出的 stream_end 后必须立刻 close()，
      // 否则后端关闭流时，浏览器原生 EventSource 会以为“网络断了”并无限自动重连！
      if (evt.type === "stream_end") {
        es.close();
      }
    } catch {
      // 忽略单条无法解析的异常数据，防止整个界面崩溃
    }
  };

  es.onerror = (err) => {
    // 连接出错时关闭，避免无限重试刷屏，并通知上层更新状态
    es.close();
    onError?.(err);
  };

  return () => {
    es.close();
  };
}

/** 3. 中止正在运行的 Agent 子进程（POST /api/runs/{run_id}/cancel） */
export async function cancelRun(runId: string): Promise<RunResponse> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/cancel`, {
    method: "POST",
  });
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `中止运行失败 (HTTP ${res.status})`);
  }
  return res.json() as Promise<RunResponse>;
}

/** 4. 获取所有已落盘的历史会话摘要列表（GET /api/sessions） */
export async function fetchSessions(): Promise<SessionSummary[]> {
  const res = await fetch("/api/sessions");
  if (!res.ok) {
    throw new Error(`获取历史会话失败 (HTTP ${res.status})`);
  }
  return res.json() as Promise<SessionSummary[]>;
}

/** 5. 读取单个历史会话的完整事件数组，用于离线回放（GET /api/sessions/{session_id}） */
export async function fetchSessionEvents(
  sessionId: string,
): Promise<{ session_id: string; events: RawEvent[] }> {
  const res = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}`);
  if (!res.ok) {
    throw new Error(`读取会话详情失败 (HTTP ${res.status})`);
  }
  return res.json() as Promise<{ session_id: string; events: RawEvent[] }>;
}
