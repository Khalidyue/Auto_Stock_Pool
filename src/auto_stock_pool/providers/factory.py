from __future__ import annotations

from pathlib import Path
from typing import Any

from auto_stock_pool.config.schema import AppConfig, SourceEntry
from auto_stock_pool.providers.catalog import load_provider_catalog
from auto_stock_pool.providers.common import read_local_records
from auto_stock_pool.providers.http_json import HttpJsonProviderBackend
from auto_stock_pool.providers.models import ProviderDataError, ProviderFetchError, ProviderSpec
from auto_stock_pool.schemas.provider_records import map_provider_rows


class ProviderChain:
    def __init__(self, config: AppConfig, capability: str) -> None:
        self.config = config
        self.capability = capability
        self.catalog = load_provider_catalog(config.base_dir)
        self.cache_dir = config.path(config.system.paths.raw_dir) / "provider_cache"

    def read(self, query: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        params = query or {}
        chain = self.config.sources[self.capability]
        failures: list[str] = []
        for source_type, entry in (
            ("primary", chain.primary),
            ("secondary", chain.secondary),
            ("manual_import", chain.manual_import),
        ):
            if entry.kind == "disabled":
                continue
            try:
                rows, fallback_on_empty = self._fetch_entry(entry, params)
                if rows:
                    return rows
                if not fallback_on_empty:
                    return rows
                failures.append(f"{source_type}:{entry.kind}:empty")
            except (ProviderFetchError, ProviderDataError) as exc:
                failures.append(f"{source_type}:{entry.kind}:{exc}")
        return []

    def _fetch_entry(
        self,
        entry: SourceEntry,
        params: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], bool]:
        if entry.kind == "local_file":
            path = self.config.base_dir / entry.path
            rows = read_local_records(path)
            return self._map_rows(
                rows,
                schema_name=f"canonical_{self.capability}_v1",
                provider_name=f"local_file:{path.name}",
            ), True
        if entry.kind == "provider_ref":
            spec = self._get_spec(entry.path)
            rows = self._fetch_provider_ref(spec, params)
            return rows, spec.fallback_on_empty
        raise ProviderFetchError(
            f"Unsupported source kind {entry.kind!r} for capability {self.capability}."
        )

    def _fetch_provider_ref(self, spec: ProviderSpec, params: dict[str, Any]) -> list[dict[str, Any]]:
        if not spec.enabled:
            raise ProviderFetchError(f"Provider {spec.name} is disabled.")
        if spec.capability and spec.capability != self.capability:
            raise ProviderFetchError(
                f"Provider {spec.name} capability mismatch: expected {self.capability}, got {spec.capability}."
            )
        if spec.kind == "local_file":
            source_path = self._resolve_path(spec.options.get("path", ""))
            rows = read_local_records(source_path)
        elif spec.kind == "http_json":
            backend = HttpJsonProviderBackend(spec, self.cache_dir)
            rows = backend.fetch(params)
        else:
            raise ProviderFetchError(f"Unsupported provider kind {spec.kind!r} in catalog.")
        rows = [self._attach_query_context(row, params) for row in rows]
        return self._map_rows(rows, schema_name=spec.schema, provider_name=spec.name)

    def _map_rows(
        self,
        rows: list[dict[str, Any]],
        *,
        schema_name: str,
        provider_name: str,
    ) -> list[dict[str, Any]]:
        return map_provider_rows(
            self.capability,
            rows,
            schema_name=schema_name,
            provider_name=provider_name,
        )

    def _get_spec(self, name: str) -> ProviderSpec:
        spec = self.catalog.get(name)
        if spec is None:
            raise ProviderFetchError(f"Provider reference {name!r} not found in configs/providers.yaml.")
        return spec

    def _resolve_path(self, value: str) -> Path:
        path = Path(value)
        if path.is_absolute():
            return path
        return self.config.base_dir / value

    def _attach_query_context(self, row: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
        enriched = dict(row)
        if "symbol" not in enriched and "instrument" in params:
            enriched["symbol"] = params["instrument"]
        if "trade_date" not in enriched and "date" in enriched:
            enriched["trade_date"] = enriched["date"]
        if "trade_date" not in enriched and "trade_date" in params:
            enriched["trade_date"] = params["trade_date"]
        if "source_group" not in enriched and "source_group" in params:
            enriched["source_group"] = params["source_group"]
        return enriched
