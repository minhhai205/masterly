"""Foundational agentic engine primitives.

* :mod:`client`         — model client factory and completion kwargs.
* :mod:`usage`          — token-usage accumulator shared across rounds.
* :mod:`tool_dispatch`  — parallel tool execution with per-tool sub-traces.
* :mod:`tool_call_stream`, :mod:`think_stream` — streaming parsers.
"""

from importlib import import_module

_EXPORT_MODULES = {
    "LLMClientConfig": "client",
    "build_completion_kwargs": "client",
    "build_openai_client": "client",
    "can_use_native_tool_calling": "client",
    "MAX_PARALLEL_TOOL_CALLS": "tool_dispatch",
    "DispatchOutcome": "tool_dispatch",
    "dispatch_tool_calls": "tool_dispatch",
    "execute_tool_call": "tool_dispatch",
    "UsageTracker": "usage",
}

__all__ = list(_EXPORT_MODULES)


def __getattr__(name: str):
    module_name = _EXPORT_MODULES.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f"{__name__}.{module_name}"), name)
    globals()[name] = value
    return value
