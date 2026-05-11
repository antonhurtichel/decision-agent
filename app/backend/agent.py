"""LangGraph agent construction for the chat backend."""

from __future__ import annotations

from datetime import datetime

from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, create_react_agent

try:
    from .capabilities import ResolvedCapabilities, compose_skill_text, select_tools
    from .config import build_llm, get_langfuse_handler
except ImportError:
    from capabilities import ResolvedCapabilities, compose_skill_text, select_tools
    from config import build_llm, get_langfuse_handler


def build_agent(
    all_tools: list,
    skill_texts: dict[str, str],
    capabilities: ResolvedCapabilities,
) -> CompiledStateGraph:
    tools = select_tools(all_tools, capabilities)
    langfuse_handler = get_langfuse_handler()
    llm = build_llm(callbacks=[langfuse_handler])

    sys_prompt = _system_prompt(skill_texts, capabilities, bool(tools))
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", sys_prompt),
            ("placeholder", "{messages}"),
        ],
    )

    if not tools:
        return create_react_agent(llm, [], prompt=prompt)

    tool_node = ToolNode(tools, handle_tool_errors=True)
    return create_react_agent(llm, tool_node, prompt=prompt)


def _system_prompt(
    skill_texts: dict[str, str],
    capabilities: ResolvedCapabilities,
    has_tools: bool,
) -> str:
    current_date = datetime.now().strftime("%Y-%m-%d")
    tools_note = (
        "\nUse tools when they help answer the user; explain briefly what you did.\n\n"
        "When a tool call returns an error, read the error message carefully — it tells you what went wrong.\n"
        "Use that information to correct your approach and retry the tool call with the right parameters.\n"
        "Only give up and explain the problem to the user if you cannot resolve it after retrying."
        if has_tools
        else ""
    )
    skill_text = compose_skill_text(skill_texts, capabilities)
    workflow_section = f"\n\n{skill_text.replace('{', '{{').replace('}', '}}')}" if skill_text else ""
    return f"""You are a helpful assistant.
Today's date (UTC context): {current_date}.{tools_note}{workflow_section}"""
