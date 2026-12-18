import os
from types import SimpleNamespace

from ollama import Client


def _field(block, key, default=None):
    if isinstance(block, dict):
        return block.get(key, default)
    return getattr(block, key, default)


class LLMService:
    def __init__(self, model: str):
        self.client = Client(host=os.getenv("OLLAMA_HOST", "http://localhost:11434"))
        self.model = model

    def add_user_message(self, messages: list, message):
        messages.append(
            {"role": "user", "content": getattr(message, "content", message)}
        )

    def add_assistant_message(self, messages: list, message):
        messages.append(
            {"role": "assistant", "content": getattr(message, "content", message)}
        )

    def text_from_message(self, message) -> str:
        return "\n".join(
            b.text for b in message.content if _field(b, "type") == "text"
        )

    def _to_ollama_messages(self, messages, system=None) -> list[dict]:
        out: list[dict] = []
        if system:
            out.append({"role": "system", "content": system})

        tool_names: dict[str, str] = {}  # tool_use id -> tool name

        for msg in messages:
            role, content = msg["role"], msg["content"]

            if isinstance(content, str):
                out.append({"role": role, "content": content})
                continue

            if role == "assistant":
                texts, calls = [], []
                for b in content:
                    if _field(b, "type") == "text":
                        texts.append(_field(b, "text"))
                    elif _field(b, "type") == "tool_use":
                        tool_names[_field(b, "id")] = _field(b, "name")
                        calls.append(
                            {
                                "function": {
                                    "name": _field(b, "name"),
                                    "arguments": _field(b, "input") or {},
                                }
                            }
                        )
                entry = {"role": "assistant", "content": "\n".join(texts)}
                if calls:
                    entry["tool_calls"] = calls
                out.append(entry)
            else:  # user: plain text and/or tool results
                texts = []
                for b in content:
                    if _field(b, "type") == "tool_result":
                        out.append(
                            {
                                "role": "tool",
                                "content": str(_field(b, "content", "")),
                                "tool_name": tool_names.get(
                                    _field(b, "tool_use_id"), ""
                                ),
                            }
                        )
                    elif _field(b, "type") == "text":
                        texts.append(_field(b, "text"))
                if texts:
                    out.append({"role": "user", "content": "\n".join(texts)})
        return out

    @staticmethod
    def _to_ollama_tools(tools) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description") or "",
                    "parameters": t["input_schema"],
                },
            }
            for t in tools
        ]

    def chat(
        self,
        messages,
        system=None,
        temperature=1.0,
        stop_sequences=None,
        tools=None,
        thinking=False,
        thinking_budget=1024,
    ):
        kwargs = {
            "model": self.model,
            "messages": self._to_ollama_messages(messages, system),
            "options": {"temperature": temperature},
        }
        if stop_sequences:
            kwargs["options"]["stop"] = stop_sequences
        if tools:
            kwargs["tools"] = self._to_ollama_tools(tools)

        resp = self.client.chat(**kwargs)
        msg = resp.message
        blocks = []
        if msg.content:
            blocks.append(SimpleNamespace(type="text", text=msg.content))
        for i, call in enumerate(msg.tool_calls or []):
            blocks.append(
                SimpleNamespace(
                    type="tool_use",
                    id=f"call_{len(messages)}_{i}",
                    name=call.function.name,
                    input=dict(call.function.arguments),
                )
            )

        has_calls = any(b.type == "tool_use" for b in blocks)
        return SimpleNamespace(
            content=blocks, stop_reason="tool_use" if has_calls else "end_turn"
        )
