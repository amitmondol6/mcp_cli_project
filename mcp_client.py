import sys
import json
import asyncio
from typing import Optional, Any
from contextlib import AsyncExitStack

from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from pydantic import AnyUrl


class MCPConnection:
    def __init__(
        self,
        command: str,
        args: list[str],
        env: Optional[dict] = None,
    ):
        self._params = StdioServerParameters(command=command, args=args, env=env)
        self._session: Optional[ClientSession] = None
        self._stack = AsyncExitStack()

    async def connect(self):
        reader, writer = await self._stack.enter_async_context(
            stdio_client(self._params)
        )
        self._session = await self._stack.enter_async_context(
            ClientSession(reader, writer)
        )
        await self._session.initialize()

    def _active_session(self) -> ClientSession:
        if self._session is None:
            raise ConnectionError(
                "MCP session is not open yet. Call connect() or use 'async with'."
            )
        return self._session

    async def list_tools(self) -> list[types.Tool]:
        listing = await self._active_session().list_tools()
        return listing.tools

    async def call_tool(
        self, tool_name: str, arguments
    ) -> types.CallToolResult | None:
        return await self._active_session().call_tool(tool_name, arguments)

    async def search_news(self, **arguments):
        return await self.call_tool("search_news", arguments)

    async def get_top_headlines(self, **arguments):
        return await self.call_tool("get_top_headlines", arguments)

    async def list_prompts(self) -> list[types.Prompt]:
        listing = await self._active_session().list_prompts()
        return listing.prompts

    async def get_prompt(self, prompt_name, arguments: dict[str, str]):
        fetched = await self._active_session().get_prompt(prompt_name, arguments)
        return fetched.messages

    async def read_resource(self, uri: str) -> Any:
        fetched = await self._active_session().read_resource(AnyUrl(uri))
        first = fetched.contents[0]

        if not isinstance(first, types.TextResourceContents):
            return None
        if first.mimeType == "application/json":
            return json.loads(first.text)
        return first.text

    async def close(self):
        await self._stack.aclose()
        self._session = None

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()


async def _demo():
    async with MCPConnection(
        command="uv",
        args=["run", "mcp_server.py"],
    ) as conn:
        print(await conn.list_tools())


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(_demo())
