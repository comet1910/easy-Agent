/**
 * TypeScript 类型定义文件。
 *
 * 【为什么要单独建 types.ts？】
 * Claude Code 的 stream-json 事件结构嵌套较深。把后端接口格式、原始事件格式、
 * 以及解析后的前端视图节点格式统一定义在这里：
 * 1. 编辑器会自动提示每个字段名，避免拼写错误；
 * 2. parser.ts 和各个 UI 组件共享同一套类型，修改字段时编译器会立刻指出所有受影响的地方。
 */

/** Agent 运行状态（与后端 models.py 中的 RunStatus 保持一致，外加前端初始空闲态 idle） */
export type RunStatus = "idle" | "running" | "completed" | "failed" | "cancelled";

/** 无头模式下的工具权限策略（与后端 PermissionMode 保持一致） */
export type PermissionMode = "default" | "acceptEdits" | "bypassPermissions";

/** POST /api/runs 的请求体 */
export interface RunRequest {
  prompt: string;
  cwd: string;
  session_id?: string | null;
  permission_mode?: PermissionMode;
}

/** Claude Code result 事件中记录的单条权限拒绝明细 */
export interface PermissionDenial {
  tool_name?: string;
  tool_use_id?: string;
  tool_input?: Record<string, unknown>;
}

/** POST /api/runs 与 POST /api/runs/{id}/cancel 的响应体 */
export interface RunResponse {
  run_id: string;
  status: Exclude<RunStatus, "idle">;
  session_id: string | null;
}

/** GET /api/sessions 返回的历史会话摘要 */
export interface SessionSummary {
  session_id: string;
  updated_at: number; // Unix 时间戳（秒）
  event_count: number;
  prompt_preview: string;
  total_cost_usd: number | null;
}

/** Claude Code assistant/user 消息里的内容块 */
export interface ContentBlock {
  type: "thinking" | "text" | "tool_use" | "tool_result" | string;
  // thinking 块字段
  thinking?: string;
  // text 块字段
  text?: string;
  // tool_use 块字段
  id?: string;
  name?: string;
  input?: Record<string, unknown>;
  // tool_result 块字段
  tool_use_id?: string;
  content?: string | Array<{ type?: string; text?: string }>;
  is_error?: boolean;
}

/** Token 用量明细（来自 result 或 assistant.message.usage） */
export interface TokenUsage {
  input_tokens?: number;
  output_tokens?: number;
  cache_read_input_tokens?: number;
  cache_creation_input_tokens?: number;
}

/** assistant / user 事件里的 message 对象结构 */
export interface AgentMessagePayload {
  id?: string;
  role?: string;
  model?: string;
  content?: ContentBlock[];
  usage?: TokenUsage;
}

/**
 * 后端通过 SSE 推过来的原始事件（兼容 Claude Code 原生事件 + 后端自定义控制事件）。
 * 使用宽松的可选字段，确保遇到 Claude Code 新增字段时前端不会崩溃。
 */
export interface RawEvent {
  type: string;
  subtype?: string;
  session_id?: string;
  cwd?: string;
  model?: string;
  prompt?: string;
  timestamp?: number;
  /** 若非空，说明这条事件是由某个 Subagent（父工具调用）内部产生的 */
  parent_tool_use_id?: string | null;
  /** 在 assistant/user 事件中是消息对象；在 run_error 事件中是错误提示字符串 */
  message?: AgentMessagePayload | string;
  // result 汇总事件字段
  duration_ms?: number;
  total_cost_usd?: number;
  num_turns?: number;
  is_error?: boolean;
  usage?: TokenUsage;
  permission_denials?: PermissionDenial[];
  // 后端自定义事件（stderr / run_error / stream_end）字段
  text?: string;
  message_text?: string;
  exit_code?: number;
  status?: RunStatus;
  [key: string]: unknown;
}

/* ==================== 下面是 parser.ts 归并后的“前端视图节点”类型 ==================== */

export interface UserPromptItem {
  kind: "user_prompt";
  id: string;
  prompt: string;
  cwd?: string;
  timestamp?: number;
}

export interface ThinkingItem {
  kind: "thinking";
  id: string;
  text: string;
}

export interface TextItem {
  kind: "text";
  id: string;
  text: string;
}

export interface ToolCallItem {
  kind: "tool_call";
  id: string; // 与 Claude Code 的 tool_use.id 一致，方便后续配对 tool_result
  name: string;
  input: Record<string, unknown>;
  result?: string;
  isError: boolean;
  status: "running" | "success" | "error";
  /**
   * 【Subagent 嵌套树的核心字段】
   * 当某个工具（例如 Task / Agent）派生了子代理，子代理内部产生的思考、文本和工具调用
   * 都会通过 parent_tool_use_id 挂到这个 children 数组里，从而形成树状结构。
   */
  children: TimelineItem[];
}

export interface ErrorItem {
  kind: "error";
  id: string;
  source: "stderr" | "run_error";
  message: string;
}

/** 无头模式下工具调用被权限拦截时的提示卡片 */
export interface PermissionDeniedItem {
  kind: "permission_denied";
  id: string;
  denials: PermissionDenial[];
}

/** 主时间线或 Subagent 子树里的任意一种节点 */
export type TimelineItem =
  | UserPromptItem
  | ThinkingItem
  | TextItem
  | ToolCallItem
  | ErrorItem
  | PermissionDeniedItem;

/** 顶部状态栏展示的实时汇总指标 */
export interface TraceMetrics {
  inputTokens: number;
  outputTokens: number;
  cacheReadTokens: number;
  cacheCreationTokens: number;
  totalCostUsd: number;
  durationMs: number;
  turns: number;
  toolCallCount: number;
}

/** 左侧调用大纲（Outline）的单个跳转项 */
export interface OutlineEntry {
  id: string;
  label: string;
  sublabel?: string;
  kind: "user_prompt" | "tool_call" | "subagent";
  status?: "running" | "success" | "error";
}

/** parseEvents(events) 的完整返回结果 */
export interface ParsedTrace {
  sessionId: string | null;
  model: string | null;
  cwd: string | null;
  rootItems: TimelineItem[];
  metrics: TraceMetrics;
  outline: OutlineEntry[];
}
