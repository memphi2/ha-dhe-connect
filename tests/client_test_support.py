"""Resolve integration modules against the installed Home Assistant version."""

from __future__ import annotations

from importlib import import_module

PACKAGE_NAME = "custom_components.stiebel_dhe_connect"


def _load_component_module(module_name: str):
    return import_module(f"{PACKAGE_NAME}.{module_name}")


def _load_client():
    return _load_component_module("client")


def _load_protocol():
    return _load_component_module("protocol")
