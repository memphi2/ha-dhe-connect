"""Tests for DHE client mixin typing-context helpers."""

from __future__ import annotations

try:
    from tests.client_test_support import _load_component_module
except ModuleNotFoundError:
    from client_test_support import _load_component_module


def test_client_context_helper_is_a_runtime_noop() -> None:
    """Context helpers should only narrow types for mypy, not wrap clients."""
    context_module = _load_component_module("client_command_context")
    client = object()

    assert context_module.command_context(client) is client
