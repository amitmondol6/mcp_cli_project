import asyncio
import os
import sys
from contextlib import AsyncExitStack

from dotenv import load_dotenv

from mcp_client import MCPConnection
from core.claude import LLMService
from core.cli_chat import DocChat
from core.cli import TerminalApp

load_dotenv()

MODEL_NAME = os.getenv("OLLAMA_MODEL", "")

if not MODEL_NAME:
    raise SystemExit("Error: OLLAMA_MODEL is empty. Please set it in .env")


def _doc_server_launch() -> tuple[str, list[str]]:
    if os.getenv("USE_UV", "0") == "1":
        return "uv", ["run", "mcp_server.py"]
    return "python", ["mcp_server.py"]


async def main():
    llm = LLMService(model=MODEL_NAME)
    extra_scripts = sys.argv[1:]
    connections: dict[str, MCPConnection] = {}

    cmd, cmd_args = _doc_server_launch()

    async with AsyncExitStack() as stack:
        docs_conn = await stack.enter_async_context(
            MCPConnection(command=cmd, args=cmd_args)
        )
        connections["doc_client"] = docs_conn

        for idx, script in enumerate(extra_scripts):
            conn = await stack.enter_async_context(
                MCPConnection(command="uv", args=["run", script])
            )
            connections[f"client_{idx}_{script}"] = conn

        chat = DocChat(
            doc_client=docs_conn,
            clients=connections,
            claude_service=llm,
        )

        app = TerminalApp(chat)
        await app.initialize()
        await app.run()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(main())
