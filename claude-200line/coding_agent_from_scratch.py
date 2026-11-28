"""
从零实现的最小可运行 Coding Agent（约 200 行）。

整体机制：
1. 把工具清单拼接进系统提示词，让模型"知道"自己有哪些工具可用；
2. 通过约定好的文本协议（`tool: TOOL_NAME({json})`）让模型表达"我要调用哪个工具、参数是什么"；
3. 解析模型输出 → 本地执行真实函数 → 把结果以 `tool_result(...)` 的形式回填到对话；
4. 循环上述过程，直到模型不再请求工具、直接给出自然语言回答为止。

也就是说：模型负责"决策"，本文件负责"执行"和"循环编排"。
"""
import inspect
import json
import os
from dotenv import load_dotenv
from openai import OpenAI
from typing import List, Dict, Any, Tuple
from pathlib import Path

load_dotenv()

openai_client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

# 系统提示词模板：
# - {tool_list_str} 会被替换成所有工具的"名称 + 文档 + 签名"描述；
# - 后半段约定了"工具调用协议"：一行 `tool: NAME({JSON})`，
#   并要求用紧凑单行 JSON，便于后面用正则/切片的方式可靠解析。
#   这是整个 Agent 能够"自发调用工具"的核心约束。
SYSTEM_PROMPT = """
You are a helpful coding assistant whose goal is to help complete coding tasks. 
You have access to a series of tools you can execute. Here are the tools you have access to:

{tool_list_str}

When you want to use a tool reply with exactly one line in the format: 'tool: TOOL_NAME({{JSON_ARGS}})' and nothing else.
Use compact single-line JSON with double quotes. After receiving a tool_result(...) message, continue the task.
If no tool is needed, respond normally.
"""

# 终端输出配色：蓝色区分用户输入，黄色区分模型输出，提升交互可读性。
YOU_COLOR = "\u001b[94m"
ASSISTANT_COLOR = "\u001b[93m"
RESET_COLOR = "\u001b[0m"

# 统一处理路径：支持 ~ 展开；相对路径一律相对"当前工作目录"解析，
# 避免模型给出的相对路径被解释到不确定的位置。
def resolve_abs_path(path_str: str) -> Path:
    path = Path(path_str).expanduser()
    if not path.is_absolute():
        path = (Path.cwd() / path).resolve()
    return path

# ===== 工具实现：Agent 的"行动空间" =====
# 每个函数就是一个可被模型调用的原子能力，docstring 会被自动喂给模型当说明。
def read_file_tool(filename: str) -> Dict[str, Any]:
    """
    Gets the full content of a file provided by the user.
    :param filename: The name of the file to read.
    :return: The full content of the file.
    """
    full_path = resolve_abs_path(filename)
    print(full_path)
    with open(str(full_path), "r") as f:
        content = f.read()
    return {
        "file_path": str(full_path),
        "content": content
    }

def list_files_tool(path: str) -> Dict[str, Any]:
    """
    Lists the files in a directory provided by the user.
    :param path: The path to the directory to list files from.
    :return: A list of files in the directory.
    """
    full_path = resolve_abs_path(path)
    all_files = []
    for item in full_path.iterdir():
        all_files.append({
            "filename": item.name,
            "type": "file" if item.is_file() else "dir"
        })
    return {
        "path": str(full_path),
        "files": all_files
    }

def edit_file_tool(path: str, old_str: str, new_str: str) -> Dict[str, Any]:
    """
    Replaces first occurrence of old_str with new_str in file. If old_str is empty, creates/overwrites file with new_str.
    :param path: The path to the file to edit.
    :param old_str: The string to replace.
    :param new_str: The string to replace with.
    :return: A dictionary with the path to the file and the action taken.
    """
    full_path = resolve_abs_path(path)
    p = Path(full_path)
    if old_str == "":
        p.write_text(new_str, encoding="utf-8")
        return {
            "path": str(full_path),
            "action": "created_file"
        }
    original = p.read_text(encoding="utf-8")
    if original.find(old_str) == -1:
        return {
            "path": str(full_path),
            "action": "old_str not found"
        }
    edited = original.replace(old_str, new_str, 1)
    p.write_text(edited, encoding="utf-8")
    return {
        "path": str(full_path),
        "action": "edited"
    }

# 工具注册表：既是"给模型看的工具清单"的数据来源，
# 也是"根据模型返回的名字找到真实函数"的分发表。
# 想扩展 Agent 能力，只需在这里注册新函数。
TOOL_REGISTRY = {
    "read_file": read_file_tool,
    "list_files": list_files_tool,
    "edit_file": edit_file_tool
}

# 把一个工具"自描述"成文本：函数名、docstring、参数签名。
# 借助 inspect 自动生成说明，因此新增工具时只写 docstring 即可，
# 不需要另外维护一份给模型看的工具文档。
def get_tool_str_representation(tool_name: str) -> str:
    tool = TOOL_REGISTRY[tool_name]
    return f"""
    Name: {tool_name}
    Description: {tool.__doc__}
    Signature: {inspect.signature(tool)}
    """

# 遍历注册表，把所有工具描述拼成一大段文本，塞进 SYSTEM_PROMPT 的占位符，
# 得到本次会话真正使用的完整系统提示词。
def create_full_system_prompt() -> str:
    tool_str_repr = ""
    for tool_name in TOOL_REGISTRY:
        tool_str_repr += "TOOL\n===" + get_tool_str_representation(tool_name)
        tool_str_repr += f"\n{"="*15}\n"
    return SYSTEM_PROMPT.format(tool_list_str=tool_str_repr)

def extract_tool_invocations(text: str) -> List[Tuple[str, Dict[str, Any]]]:
    """Return list of (tool_name, args) requested in 'tool: name({...})' lines.

    The parser expects single-line, compact JSON in parentheses.
    """
    # 解析策略：逐行扫描，只关心以 "tool:" 开头的行；
    # 用 raw_decode 解析括号内的 JSON（它会忽略 JSON 之后的多余字符，
    # 因此右括号等尾部内容不需要额外处理）。
    invocations: List[Tuple[str, Dict[str, Any]]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line.startswith("tool:"):
            continue
        # Expected format: tool: NAME(JSON)
        try:
            after = line[len("tool:") :].strip()
            # 在第一个 "(" 处切开：左边是工具名，右边是参数 JSON
            name, rest = after.split("(", 1)
            name = name.strip()
            args, _ = json.JSONDecoder().raw_decode(rest)
            invocations.append((name, args))
        except Exception:
            # Ignore malformed tool requests
            continue
    return invocations

# 调用一次大模型：把完整对话历史（含工具结果）作为输入，
# 返回模型这一步的文本输出（可能是自然语言，也可能是工具调用行）。
def execute_llm_call(conversation: List[Dict[str, str]]) -> str:
    response = openai_client.responses.create(
        model="gpt-5.6-terra",
        input=conversation,
        max_output_tokens=5000,
    )
    return response.output_text

# Agent 主循环，包含两层 while：
# - 外层：等待用户输入，一次用户消息对应一轮完整任务；
# - 内层：模型 ↔ 工具 的推理循环，直到模型不再请求工具为止。
# 对话历史只用一个列表 conversation 承载，模型每一步都能看到之前的工具结果。
def run_coding_agent_loop():
    conversation = [{
        # 系统提示词以 developer 角色放在对话最前面，作为模型的长期行为约束
        "role": "developer",
        "content": create_full_system_prompt()
    }] 
    while True:
        try:
            user_msg = input(f"{YOU_COLOR}You{RESET_COLOR}: ")
        except (EOFError, KeyboardInterrupt):
            # Ctrl+C / Ctrl+D：安全退出整个 Agent
            break
        conversation.append({
            "role": "user",
            "content": user_msg.strip()
        })
        # 内层循环 = "思考 → 行动 → 观察" 的 ReAct 式迭代
        while True:
            assistant_resp = execute_llm_call(conversation)
            tool_invocations = extract_tool_invocations(assistant_resp)
            if not tool_invocations:
                # 没有工具调用请求 ⇒ 本轮任务结束，把最终回答交给用户
                print(f"{ASSISTANT_COLOR}Assistant{RESET_COLOR}: {assistant_resp}")
                conversation.append({
                    "role": "assistant",
                    "content": assistant_resp
                })
                break
            # 有工具调用：先把模型这步的输出存进历史（保证上下文连贯），再逐个执行
            print(f"{ASSISTANT_COLOR}Assistant{RESET_COLOR}: {assistant_resp}")
            conversation.append({
                "role": "assistant",
                "content": assistant_resp
            })
            for name, args in tool_invocations:
                tool = TOOL_REGISTRY[name]
                resp = []
                # 按工具名分发到对应函数，并用 args.get 提供缺省值，防止参数缺失导致崩溃
                if name == "read_file":
                    resp = tool(args.get("filename", "."))
                elif name == "list_files":
                    resp = tool(args.get("path", "."))
                elif name == "edit_file":
                    resp = tool(args.get("path", "."), args.get("old_str", ""), args.get("new_str", ""))
                # 把执行结果序列化后回填成一条 user 消息，
                # 模型下一轮就能"看到"工具返回的真实内容并继续推理
                conversation.append({
                    "role": "user",
                    "content": f"tool_result({json.dumps(resp)})"
                })
            


if __name__ == "__main__":
    run_coding_agent_loop()