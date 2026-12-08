"""Typed, secret-aware view over config.jsonc.

All non-secret defaults live in config.jsonc. Only credentials and deployment
hostnames are read from the environment (root .env in Docker, environment in
CI). The module never reads a .env file directly: uvicorn/dotenv or Compose
inject the values before the process starts.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any


def _strip_jsonc(raw: str) -> str:
    """Remove // and /* */ comments without touching string literals."""
    out: list[str] = []
    in_string = False
    escaped = False
    index = 0
    while index < len(raw):
        char = raw[index]
        nxt = raw[index + 1] if index + 1 < len(raw) else ""
        if in_string:
            out.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            index += 1
            continue
        if char == "/" and nxt == "/":
            while index < len(raw) and raw[index] != "\n":
                index += 1
            continue
        if char == "/" and nxt == "*":
            index += 2
            while index < len(raw) - 1 and not (raw[index] == "*" and raw[index + 1] == "/"):
                index += 1
            index += 2
            continue
        out.append(char)
        index += 1
    return "".join(out)


def _default_config_path() -> Path:
    override = os.environ.get("INSIGHT_CONFIG_FILE")
    if override:
        return Path(override)
    packaged = Path("/app/config.jsonc")
    if packaged.exists():
        return packaged
    return Path(__file__).resolve().parents[2] / "config.jsonc"


@lru_cache(maxsize=1)
def get_config() -> dict[str, Any]:
    path = _default_config_path()
    return json.loads(_strip_jsonc(path.read_text(encoding="utf-8")))


def param(section: str, key: str, default: Any = None) -> Any:
    return get_config().get("settings", {}).get(section, {}).get(key, default)


def prompt(name: str, default: str = "") -> str:
    return str(get_config().get("prompts", {}).get(name, default))


def secret(name: str, *, required: bool = False) -> str:
    value = os.environ.get(name, "").strip()
    if required and not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def base_url(section: str) -> str:
    env_key = {
        "classifier": "NVIDIA_BASE_URL",
        "database": "MONGODB_URI",
        "messaging": "INSIGHT_WA_URL",
    }.get(section, "")
    return os.environ.get(env_key, "").strip() or str(param(section, "base_url", param(section, "uri", "")))


def model_for(section: str) -> str:
    env_key = {"classifier": "NVIDIA_MODEL"}.get(section, "")
    return os.environ.get(env_key, "").strip() or str(param(section, "model", ""))


def seed_path(name: str) -> Path:
    root = Path(__file__).resolve().parents[2]
    return root / str(get_config().get("seed", {}).get(name, ""))
