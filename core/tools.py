import json
from typing import Optional, Literal, List

from mcp.types import CallToolResult, Tool, TextContent
from anthropic.types import Message, ToolResultBlockParam

from mcp_client import MCPConnection


class ToolRegistry:
    @classmethod
    async def collect_tools(cls, clients: dict[str, MCPConnection]) -> list[Tool]:
        collected = []
        for conn in clients.values():
            for tool in await conn.list_tools():
                collected.append(
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "input_schema": tool.inputSchema,
                    }
                )
        return collected

    @classmethod
    async def _owner_of_tool(
        cls, clients: list[MCPConnection], tool_name: str
    ) -> Optional[MCPConnection]:
        for conn in clients:
            if any(t.name == tool_name for t in await conn.list_tools()):
                return conn
        return None

    @classmethod
    def _result_block(
        cls,
        tool_use_id: str,
        text: str,
        status: Literal["success", "error"],
    ) -> ToolResultBlockParam:
        return {
            "type": "tool_result",
            "tool_use_id": tool_use_id,
            "content": text,
            "is_error": status == "error",
        }

    @classmethod
    async def run_tool_calls(
        cls, clients: dict[str, MCPConnection], message: Message
    ) -> List[ToolResultBlockParam]:
        calls = [b for b in message.content if b.type == "tool_use"]
        results: list[ToolResultBlockParam] = []

        for call in calls:
            owner = await cls._owner_of_tool(list(clients.values()), call.name)

            if owner is None:
                results.append(
                    cls._result_block(call.id, "Tool not found", "error")
                )
                continue

            try:
                output: CallToolResult | None = await owner.call_tool(
                    call.name, call.input
                )
                texts = [
                    part.text
                    for part in (output.content if output else [])
                    if isinstance(part, TextContent)
                ]
                failed = bool(output and output.isError)
                results.append(
                    cls._result_block(
                        call.id,
                        json.dumps(texts),
                        "error" if failed else "success",
                    )
                )
            except Exception as exc:
                msg = f"Error executing tool '{call.name}': {exc}"
                print(msg)
                results.append(
                    cls._result_block(call.id, json.dumps({"error": msg}), "error")
                )

        return results
