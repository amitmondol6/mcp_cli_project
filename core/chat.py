from anthropic.types import MessageParam

from core.claude import LLMService
from core.tools import ToolRegistry
from mcp_client import MCPConnection


class ChatEngine:
    def __init__(self, claude_service: LLMService, clients: dict[str, MCPConnection]):
        self.claude_service: LLMService = claude_service
        self.clients: dict[str, MCPConnection] = clients
        self.messages: list[MessageParam] = []

    async def _prepare_query(self, query: str):
        self.messages.append({"role": "user", "content": query})

    async def run(self, query: str) -> str:
        await self._prepare_query(query)
        llm = self.claude_service

        while True:
            reply = llm.chat(
                messages=self.messages,
                tools=await ToolRegistry.collect_tools(self.clients),
            )
            llm.add_assistant_message(self.messages, reply)

            if reply.stop_reason != "tool_use":
                return llm.text_from_message(reply)

            print(llm.text_from_message(reply))
            tool_results = await ToolRegistry.run_tool_calls(self.clients, reply)
            llm.add_user_message(self.messages, tool_results)
