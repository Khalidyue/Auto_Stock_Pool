from __future__ import annotations

from pathlib import Path
from typing import Any

from auto_stock_pool.config.schema import AppConfig, SourceEntry
from auto_stock_pool.providers.catalog import load_provider_catalog
from auto_stock_pool.providers.common import read_local_records
from auto_stock_pool.providers.health import (
    ProviderAttempt,
    ProviderCandidateSnapshot,
    ProviderHealthAdjudicator,
    ProviderHealthState,
    ProviderReadResult,
    capability_health_policy,
)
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
        return self.read_result(query).rows

    def read_result(self, query: dict[str, Any] | None = None) -> ProviderReadResult:
        params = query or {}
        chain = self.config.sources[self.capability]
        policy = capability_health_policy(self.capability)
        adjudicator = ProviderHealthAdjudicator(self.capability, policy)
        attempts: list[ProviderAttempt] = []

        for source_type, entry in self._entries(chain):
            if entry.kind == "disabled":
                continue

            provider_name = self._entry_provider_name(entry)
            try:
                rows, fallback_on_empty = self._fetch_entry(entry, params)
            except (ProviderFetchError, ProviderDataError) as exc:
                attempts.append(
                    ProviderAttempt(
                        source_type=source_type,
                        source_kind=entry.kind,
                        provider_name=provider_name,
                        state=ProviderHealthState.UNAVAILABLE,
                        reason_codes=[self._reason_code(exc)],
                        details={"message": str(exc)},
                    )
                )
                continue

            if not rows:
                attempts.append(
                    ProviderAttempt(
                        source_type=source_type,
                        source_kind=entry.kind,
                        provider_name=provider_name,
                        state=ProviderHealthState.UNAVAILABLE,
                        reason_codes=["PROVIDER_EMPTY"],
                    )
                )
                if fallback_on_empty:
                    continue
                break

            candidate = ProviderCandidateSnapshot(
                source_type=source_type,
                source_kind=entry.kind,
                provider_name=provider_name,
                rows=rows,
                stale_reason=self._stale_reason(rows, params),
                conflict_reason=self._conflict_reason(chain, source_type, rows, params),
            )
            adjudicated = adjudicator.adjudicate_candidate(candidate=candidate, attempts=attempts)
            if adjudicated is not None:
                return adjudicated

        return adjudicator.finalize_unavailable(attempts)

    def _entries(self, chain: object) -> list[tuple[str, SourceEntry]]:
        return [
            ("primary", chain.primary),
            ("secondary", chain.secondary),
            ("manual_import", chain.manual_import),
        ]

    def _fetch_entry(
        self,
        entry: SourceEntry,
        params: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], bool]:
        if entry.kind == "local_file":
            rendered_path = entry.path.format(**params) if "{" in entry.path else entry.path
            path = self.config.base_dir / rendered_path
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
            option_path = str(spec.options.get("path", ""))
            rendered_path = option_path.format(**params) if "{" in option_path else option_path
            source_path = self._resolve_path(rendered_path)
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

    def _entry_provider_name(self, entry: SourceEntry) -> str:
        if entry.kind == "provider_ref":
            return entry.path
        if entry.kind == "local_file":
            return f"local_file:{Path(entry.path).name}"
        return entry.kind

    def _stale_reason(self, rows: list[dict[str, Any]], params: dict[str, Any]) -> str | None:
        policy = capability_health_policy(self.capability)
        if not policy.freshness_field:
            return None
        expected_date = self._expected_date(params)
        if not expected_date:
            return None
        row_dates = {self._row_date(row, policy.freshness_field) for row in rows}
        row_dates.discard("")
        if not row_dates:
            return f"{self.capability.upper()}_FRESHNESS_MISSING"
        if expected_date not in row_dates:
            return f"{self.capability.upper()}_STALE"
        return None

    def _expected_date(self, params: dict[str, Any]) -> str:
        for key in ("trade_date", "verification_session_date", "end_date", "selection_trade_date"):
            value = str(params.get(key, "")).strip()
            if value:
                return value[:10]
        end_ts = str(params.get("end_ts", "")).strip()
        return end_ts[:10] if end_ts else ""

    def _row_date(self, row: dict[str, Any], field_name: str) -> str:
        value = str(row.get(field_name, "")).strip()
        return value[:10]

    def _conflict_reason(
        self,
        chain: object,
        source_type: str,
        primary_rows: list[dict[str, Any]],
        params: dict[str, Any],
    ) -> str | None:
        policy = capability_health_policy(self.capability)
        if source_type != "primary" or not policy.compare_with_secondary or chain.secondary.kind == "disabled":
            return None
        try:
            secondary_rows, _ = self._fetch_entry(chain.secondary, params)
        except (ProviderFetchError, ProviderDataError):
            return None
        if not secondary_rows:
            return None
        if self._fingerprint(primary_rows) != self._fingerprint(secondary_rows):
            return f"{self.capability.upper()}_SOURCE_CONFLICT"
        return None

    def _fingerprint(self, rows: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
        fields = self._comparison_fields()
        keys = self._identity_fields()
        fingerprint: list[tuple[Any, ...]] = []
        for row in rows:
            identity = tuple(row.get(key) for key in keys)
            values = tuple(row.get(field) for field in fields)
            fingerprint.append(identity + values)
        return sorted(fingerprint)

    def _identity_fields(self) -> list[str]:
        if self.capability == "announcements":
            return ["symbol", "report_period", "announcement_type"]
        if self.capability == "verification_import":
            return ["symbol", "selection_trade_date", "verification_session_date"]
        if self.capability == "intraday_events":
            return ["symbol", "event_time", "event_type"]
        return ["symbol", "trade_date"]

    def _comparison_fields(self) -> list[str]:
        if self.capability == "announcements":
            return ["publish_ts", "effective_trade_date", "headline"]
        if self.capability == "market_bars":
            return ["open", "high", "low", "close", "volume", "amount"]
        if self.capability == "capital_flow":
            return ["volume_ratio", "turnover_pct", "net_main_inflow_5d", "price_change_pct"]
        if self.capability == "northbound":
            return ["northbound_net_buy_5d", "northbound_holding_change_5d"]
        if self.capability == "intraday_events":
            return ["last_price", "reference_price", "volume_ratio", "turnover_pct", "flow_strength", "is_suspended"]
        return []

    def _reason_code(self, exc: Exception) -> str:
        name = type(exc).__name__.upper()
        message = str(exc).upper()
        if "TIMEOUT" in name or "TIMEOUT" in message:
            return "PROVIDER_TIMEOUT"
        if isinstance(exc, ProviderDataError):
            return "PROVIDER_DATA_ERROR"
        return "PROVIDER_FETCH_ERROR"
