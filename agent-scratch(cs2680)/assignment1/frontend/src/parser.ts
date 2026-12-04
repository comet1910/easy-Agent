/**
 * 【核心大脑】纯函数事件归并器（parser.ts）。
 *
 * 为什么要写成纯函数 `parseEvents(events: RawEvent[]) => ParsedTrace`？
 * 1. 数据来源统一：不管是实时 SSE 推过来的事件，还是从历史 .jsonl 加载的事件，
 *    都是同一个 RawEvent[] 数组，一套解析逻辑同时搞定“实时直播”和“离线回放”。
 * 2. 零状态同步 Bug：不需要手动维护十几个零散 state，只要 events 数组变了，
 *    React 通过 useMemo 自动重新算出最新的树状轨迹和成本统计。
 */

import type {
  ContentBlock,
  OutlineEntry,
  ParsedTrace,
  RawEvent,
  TimelineItem,
  ToolCallItem,
  TraceMetrics,
} from "./types";

/** 把 tool_result 的 content 字段（可能是字符串，也可能是对象数组）统一转成可读字符串 */
function normalizeToolResult(content: ContentBlock["content"]): string {
  if (content === undefined || content === null) {
    return "";
  }
  if (typeof content === "string") {
    return content;
  }
  if (Array.isArray(content)) {
    return content
      .map((part) => (typeof part === "string" ? part : part.text ?? JSON.stringify(part)))
      .join("\n");
  }
  return JSON.stringify(content, null, 2);
}

/** 为工具卡片和大纲提取一行简短的参数摘要（如文件路径、命令或子任务描述） */
export function summarizeToolInput(
  name: string,
  input: Record<string, unknown>,
): string {
  // 常见工具的重点参数名
  const candidateKeys = [
    "file_path",
    "path",
    "command",
    "pattern",
    "description",
    "prompt",
    "query",
    "url",
  ];
  for (const key of candidateKeys) {
    const val = input[key];
    if (typeof val === "string" && val.trim()) {
      return val.length > 70 ? `${val.slice(0, 70)}...` : val;
    }
  }
  const keys = Object.keys(input);
  if (keys.length === 0) return name;
  const fallback = JSON.stringify(input);
  return fallback.length > 70 ? `${fallback.slice(0, 70)}...` : fallback;
}

/**
 * 将线性原始事件流归并成结构化轨迹树（含工具配对、Subagent 嵌套、实时指标与大纲）。
 */
export function parseEvents(events: RawEvent[]): ParsedTrace {
  let sessionId: string | null = null;
  let model: string | null = null;
  let cwd: string | null = null;

  // 主时间线上的顶层节点
  const rootItems: TimelineItem[] = [];
  // 按 tool_use_id 建立索引，用于：
  // 1) 收到 tool_result 时快速找到对应的工具卡片并填入结果；
  // 2) 收到带 parent_tool_use_id 的事件时，挂到对应父卡片的 children 里形成 Subagent 树。
  const toolCallMap = new Map<string, ToolCallItem>();

  const metrics: TraceMetrics = {
    inputTokens: 0,
    outputTokens: 0,
    cacheReadTokens: 0,
    cacheCreationTokens: 0,
    totalCostUsd: 0,
    durationMs: 0,
    turns: 0,
    toolCallCount: 0,
  };

  /**
   * 辅助函数：把一个视图节点放到正确的位置。
   * - 如果存在 parentToolUseId 且能在 toolCallMap 里找到父卡片，就作为 Subagent 子节点挂进去；
   * - 否则直接放到主时间线 rootItems 里。
   */
  const appendItem = (item: TimelineItem, parentToolUseId?: string | null) => {
    if (parentToolUseId && toolCallMap.has(parentToolUseId)) {
      toolCallMap.get(parentToolUseId)!.children.push(item);
    } else {
      rootItems.push(item);
    }
  };

  events.forEach((evt, idx) => {
    // 尽量从任意包含 session_id 的事件里捕获会话 ID
    if (evt.session_id) {
      sessionId = evt.session_id;
    }

    // 1. 用户提问（由我们 Step 2 的后端 runner.py 主动记录）
    if (evt.type === "user_prompt" && evt.prompt) {
      rootItems.push({
        kind: "user_prompt",
        id: `prompt-${idx}`,
        prompt: evt.prompt,
        cwd: evt.cwd,
        timestamp: evt.timestamp,
      });
      if (evt.cwd) cwd = evt.cwd;
      return;
    }

    // 2. 系统初始化事件（system/init）
    if (evt.type === "system" && evt.subtype === "init") {
      if (evt.model) model = evt.model;
      if (evt.cwd) cwd = evt.cwd;
      return;
    }

    // 3. 模型输出事件（assistant）：可能包含 thinking、text、tool_use 多种内容块
    if (
      evt.type === "assistant" &&
      typeof evt.message === "object" &&
      evt.message !== null &&
      evt.message.content
    ) {
      if (evt.message.model && !model) {
        model = evt.message.model;
      }
      const parentId = evt.parent_tool_use_id;

      evt.message.content.forEach((block, bIdx) => {
        if (block.type === "thinking" && block.thinking) {
          appendItem(
            {
              kind: "thinking",
              id: `think-${idx}-${bIdx}`,
              text: block.thinking,
            },
            parentId,
          );
        } else if (block.type === "text" && block.text) {
          appendItem(
            {
              kind: "text",
              id: `text-${idx}-${bIdx}`,
              text: block.text,
            },
            parentId,
          );
        } else if (block.type === "tool_use") {
          const toolId = block.id || `tool-${idx}-${bIdx}`;
          const card: ToolCallItem = {
            kind: "tool_call",
            id: toolId,
            name: block.name || "UnknownTool",
            input: block.input || {},
            isError: false,
            status: "running",
            children: [],
          };
          toolCallMap.set(toolId, card);
          metrics.toolCallCount += 1;
          appendItem(card, parentId);
        }
      });
      return;
    }

    // 4. 工具返回事件（user）：按 tool_use_id 回填到前面创建的 ToolCallItem 卡片里
    if (
      evt.type === "user" &&
      typeof evt.message === "object" &&
      evt.message !== null &&
      evt.message.content
    ) {
      evt.message.content.forEach((block) => {
        if (block.type === "tool_result" && block.tool_use_id) {
          const card = toolCallMap.get(block.tool_use_id);
          if (card) {
            card.result = normalizeToolResult(block.content);
            card.isError = Boolean(block.is_error);
            card.status = card.isError ? "error" : "success";
          }
        }
      });
      return;
    }

    // 5. 最终汇总事件（result）：累加每一轮的耗时、费用与 Token 明细
    // （多轮 --resume 会话里会出现多条 result，累加后就是整个会话的总账单）
    if (evt.type === "result") {
      metrics.durationMs += evt.duration_ms ?? 0;
      metrics.totalCostUsd += evt.total_cost_usd ?? 0;
      metrics.turns += evt.num_turns ?? 0;
      if (evt.usage) {
        metrics.inputTokens += evt.usage.input_tokens ?? 0;
        metrics.outputTokens += evt.usage.output_tokens ?? 0;
        metrics.cacheReadTokens += evt.usage.cache_read_input_tokens ?? 0;
        metrics.cacheCreationTokens += evt.usage.cache_creation_input_tokens ?? 0;
      }
      // 如果无头模式下有工具因为权限被自动拦截，生成一条醒目的提示卡片
      if (Array.isArray(evt.permission_denials) && evt.permission_denials.length > 0) {
        rootItems.push({
          kind: "permission_denied",
          id: `perm-${idx}`,
          denials: evt.permission_denials,
        });
      }
      return;
    }

    // 6. 后端捕获的错误输出（stderr / run_error）
    if (evt.type === "stderr" && evt.text) {
      rootItems.push({
        kind: "error",
        id: `stderr-${idx}`,
        source: "stderr",
        message: evt.text,
      });
      return;
    }
    if (evt.type === "run_error") {
      const errMsg =
        typeof evt.message === "string"
          ? evt.message
          : JSON.stringify(evt);
      rootItems.push({
        kind: "error",
        id: `err-${idx}`,
        source: "run_error",
        message: errMsg,
      });
    }
  });

  // 7. 从顶层轨迹里提取左侧“调用大纲（Outline）”，方便长轨迹一键跳转
  const outline: OutlineEntry[] = [];
  for (const item of rootItems) {
    if (item.kind === "user_prompt") {
      outline.push({
        id: item.id,
        label: "User Prompt",
        sublabel:
          item.prompt.length > 36 ? `${item.prompt.slice(0, 36)}...` : item.prompt,
        kind: "user_prompt",
      });
    } else if (item.kind === "tool_call") {
      const isSubagent =
        item.children.length > 0 ||
        item.name === "Task" ||
        item.name === "Agent";
      outline.push({
        id: item.id,
        label: isSubagent ? `Subagent · ${item.name}` : item.name,
        sublabel: summarizeToolInput(item.name, item.input),
        kind: isSubagent ? "subagent" : "tool_call",
        status: item.status,
      });
    }
  }

  return {
    sessionId,
    model,
    cwd,
    rootItems,
    metrics,
    outline,
  };
}
