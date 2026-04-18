"""Configuration loading for the lightweight personal tool."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

import yaml

from pratical_tools.exceptions import ConfigurationError


class DataMode(str, Enum):
    FIXTURE = "fixture"
    REAL_TUSHARE = "real_tushare"
    REAL_AKSHARE = "real_akshare"
    HYBRID = "hybrid"


@dataclass(slots=True)
class AppConfig:
    base_dir: Path
    config_dir: Path
    config_version: str
    config_hash: str
    default_data_mode: DataMode
    paths: dict[str, str]
    data: dict[str, Any]
    premarket: dict[str, Any]
    intraday: dict[str, Any]
    watchlists: dict[str, list[str]]
    sectors: dict[str, Any]

    def resolve(self, value: str) -> Path:
        """Resolve a repo-relative path from configuration."""

        path = Path(value)
        if path.is_absolute():
            return path
        return self.base_dir / path


def load_app_config(base_dir: str | Path) -> AppConfig:
    """Load YAML configuration files from pratical_tools/config."""

    resolved_base = Path(base_dir).resolve()
    config_dir = resolved_base / "pratical_tools" / "config"
    required_files = {
        "app": config_dir / "app.yaml",
        "data": config_dir / "data.yaml",
        "premarket": config_dir / "premarket.yaml",
        "intraday": config_dir / "intraday.yaml",
        "watchlists": config_dir / "watchlists.yaml",
        "sectors": config_dir / "sectors.yaml",
    }
    loaded: dict[str, Any] = {}
    for label, path in required_files.items():
        if not path.exists():
            raise ConfigurationError(f"Missing config file: {path}")
        loaded[label] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    payload_for_hash = json.dumps(loaded, ensure_ascii=False, sort_keys=True)
    app_payload = loaded["app"]
    mode_text = str(app_payload.get("default_data_mode", DataMode.FIXTURE.value))
    try:
        default_mode = DataMode(mode_text)
    except ValueError as exc:
        raise ConfigurationError(f"Unsupported default_data_mode: {mode_text}") from exc

    return AppConfig(
        base_dir=resolved_base,
        config_dir=config_dir,
        config_version=str(app_payload.get("config_version", "v1")),
        config_hash=hashlib.sha256(payload_for_hash.encode("utf-8")).hexdigest()[:12],
        default_data_mode=default_mode,
        paths=dict(app_payload.get("paths", {})),
        data=dict(loaded["data"]),
        premarket=dict(loaded["premarket"]),
        intraday=dict(loaded["intraday"]),
        watchlists={key: list(value or []) for key, value in loaded["watchlists"].items()},
        sectors=dict(loaded["sectors"]),
    )
