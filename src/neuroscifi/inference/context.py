"""Local long-context policy and prompt budgeting. Never send a private prompt to a token-count service."""
import json
import os


MAC_MODEL = "qwen3-30b-a3b-instruct-2507-q8_0"
SPARK_MODEL = "qwen3-30b-a3b-instruct-2507-fp8"


def dialogue_enabled(gateway, *, spoken=False):
    """Automatic only for the verified text stack. An explicit setting takes precedence."""
    if "NSF_LONG_CONTEXT" in os.environ:
        return enabled(gateway)
    cfg = getattr(gateway, "cfg", None)
    model = getattr(cfg, "model", None)
    if (spoken or model not in (SPARK_MODEL, MAC_MODEL) or not getattr(cfg, "reasoning", False)
            or getattr(cfg, "base_url", "").rstrip("/") != "http://127.0.0.1:8811/v1"
            or getattr(cfg, "max_context_tokens", 0) < 24000 or not hasattr(gateway, "locality")):
        return False
    if gateway.locality()[0] != "loopback":
        return False
    from ..machine.facts import is_dgx_spark, native_mac_chat
    if model == SPARK_MODEL:
        return is_dgx_spark()
    from .config import key_path
    return native_mac_chat(model, key_path(cfg))


def enabled(gateway):
    """Explicit opt-in to the full trial, including research and the general gateway budget."""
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
