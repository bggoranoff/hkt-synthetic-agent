"""Orchestration layer that enforces tool-call sequencing rules."""

from src.tools import execute_tool


def orchestrate_tool_call(tool_name: str, tool_args: dict, history: list[dict]) -> dict:
    """Execute a tool, enforcing required sequencing constraints."""
    if tool_name == "process_refund" and not _profile_retrieved(history):
        return {"error": "get_customer_profile must be called before process_refund to verify customer identity."}
    return execute_tool(tool_name, tool_args)


def _profile_retrieved(history: list[dict]) -> bool:
    for msg in history:
        if msg["role"] == "assistant" and isinstance(msg["content"], list):
            for block in msg["content"]:
                if (
                    isinstance(block, dict)
                    and block.get("type") == "tool_use"
                    and block.get("name") == "get_customer_profile"
                ):
                    return True
    return False
