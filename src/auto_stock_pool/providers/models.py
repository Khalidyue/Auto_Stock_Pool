from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class ProviderFetchError(RuntimeError):
    pass


class ProviderDataError(RuntimeError):
    pass


@dataclass(slots=True)
class ProviderRetryPolicy:
    max_attempts: int = 3
    backoff_seconds: float = 1.0
    retryable_status_codes: list[int] = field(
        default_factory=lambda: [408, 429, 500, 502, 503, 504]
    )


@dataclass(slots=True)
class ProviderCacheConfig:
    enabled: bool = True
    ttl_seconds: int = 900
    key_fields: list[str] = field(default_factory=list)
    allow_stale_on_error: bool = True


@dataclass(slots=True)
class ProviderFetchMetadata:
    request_attempts: int = 0
    used_cache: bool = False
    cache_status: str = "disabled"
    timed_out: bool = False
    stale: bool = False


@dataclass(slots=True)
class ProviderFetchResult:
    rows: list[dict[str, Any]]
    metadata: ProviderFetchMetadata = field(default_factory=ProviderFetchMetadata)


@dataclass(slots=True)
class ProviderRequestConfig:
    method: str = "GET"
    url: str = ""
    timeout_seconds: float = 8.0
    params: dict[str, Any] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    data_path: str = ""


@dataclass(slots=True)
class ProviderSpec:
    name: str
    capability: str
    kind: str
    schema: str
    stability_tier: str = "unknown"
    enabled: bool = True
    timestamp_timezone: str = "Asia/Shanghai"
    fallback_on_empty: bool = True
    notes: list[str] = field(default_factory=list)
    request: ProviderRequestConfig = field(default_factory=ProviderRequestConfig)
    retry: ProviderRetryPolicy = field(default_factory=ProviderRetryPolicy)
    cache: ProviderCacheConfig = field(default_factory=ProviderCacheConfig)
    options: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, name: str, payload: dict[str, Any]) -> "ProviderSpec":
        return cls(
            name=name,
            capability=payload.get("capability", ""),
            kind=payload.get("kind", "disabled"),
            schema=payload.get("schema", ""),
            stability_tier=payload.get("stability_tier", "unknown"),
            enabled=bool(payload.get("enabled", True)),
            timestamp_timezone=payload.get("timestamp_timezone", "Asia/Shanghai"),
            fallback_on_empty=bool(payload.get("fallback_on_empty", True)),
            notes=list(payload.get("notes", [])),
            request=ProviderRequestConfig(**payload.get("request", {})),
            retry=ProviderRetryPolicy(**payload.get("retry", {})),
            cache=ProviderCacheConfig(**payload.get("cache", {})),
            options=dict(payload.get("options", {})),
        )
