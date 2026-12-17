"""Local long-context evaluation. Never send a private prompt to a token-count service."""
import json
import os


def enabled(gateway):
    return (os.environ.get("NSF_LONG_CONTEXT") == "1" and hasattr(gateway, "locality")
            and gateway.locality()[0] == "loopback")


def providers(db):
    """A request-local snapshot for detecting changes while an answer is being drawn."""
    from .config import get_config
    return tuple(get_config(db, name) for name in ("chat", "embed", "rerank"))


def estimate(messages, *, tools=None, tool_choice=None, response_format=None):
    """Byte fallback for byte-level BPE, with room for chat-template control tokens.

    This deliberately over-reserves. Only the serving tokenizer can report actual usage.
    Include complete tool calls and results. Never truncate a message to make it fit.
    """
    def size(value):
        if not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False)
        return len(value.encode("utf-8"))

    return (64 + sum(16 + sum(size(v) for k, v in m.items()
                              if k in ("role", "name", "content", "tool_calls", "tool_call_id"))
                     for m in messages)
            + sum(32 + size(v) for v in (tools, tool_choice, response_format) if v is not None))
