"""Load config.yaml (+ .env) into a dict with dotted access helpers."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from . import ConfigError


class Config(dict):
    """dict with cfg.get_path("limits.per_day", default) and attribute access."""

    def __getattr__(self, key: str) -> Any:
        try:
            value = self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc
        return Config(value) if isinstance(value, dict) else value

    def get_path(self, dotted: str, default: Any = None) -> Any:
        node: Any = self
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node


def engine_root(start: str | Path | None = None) -> Path:
    """Folder of the engine (where config.yaml lives)."""
    here = Path(start or os.getcwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / "config.yaml").exists():
            return folder
    return here


def load_env(root: Path) -> None:
    """Load .env from the engine and optional ~/kenso-automations/_shared/notify.env."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # dotenv is optional
        return
    shared = Path.home() / "kenso-automations" / "_shared" / "notify.env"
    if shared.exists():
        load_dotenv(shared, override=False)
    if (root / ".env").exists():
        load_dotenv(root / ".env", override=True)


def load_config(path: str | Path = "config.yaml") -> Config:
    import yaml

    p = Path(path)
    if not p.is_absolute():
        p = engine_root() / p
    if not p.exists():
        raise ConfigError(f"config file not found: {p}")
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"config.yaml is not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError("config.yaml must be a mapping at the top level")
    load_env(p.parent)
    cfg = Config(data)
    cfg["_root"] = str(p.parent)
    return cfg


def secret(name: str, default: str | None = None, required: bool = False) -> str | None:
    value = os.environ.get(name, default)
    if required and not value:
        raise ConfigError(f"missing {name} in .env")
    return value
