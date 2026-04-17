from __future__ import annotations

from pathlib import Path

import yaml

from auto_stock_pool.providers.models import ProviderSpec


def load_provider_catalog(base_dir: str | Path) -> dict[str, ProviderSpec]:
    root = Path(base_dir).resolve()
    path = root / "configs" / "providers.yaml"
    if not path.exists():
        return {}
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    providers = payload.get("providers", {})
    return {
        name: ProviderSpec.from_dict(name, spec)
        for name, spec in providers.items()
    }
