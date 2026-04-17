from __future__ import annotations

from auto_stock_pool.config.schema import AppConfig
from auto_stock_pool.storage.backends import ManagedArtifactStore


def build_artifact_store(config: AppConfig) -> ManagedArtifactStore:
    return ManagedArtifactStore(config)
