from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from auto_stock_pool.providers.models import ProviderFetchError, ProviderSpec


def _substitute(value: Any, query: dict[str, Any]) -> Any:
    if isinstance(value, str):
        return value.format(**query)
    if isinstance(value, dict):
        return {key: _substitute(item, query) for key, item in value.items()}
    if isinstance(value, list):
        return [_substitute(item, query) for item in value]
    return value


def _extract_path(payload: Any, dotted_path: str) -> Any:
    current = payload
    for part in dotted_path.split("."):
        if part == "":
            continue
        if isinstance(current, dict):
            current = current.get(part)
            continue
        if isinstance(current, list) and part.isdigit():
            current = current[int(part)]
            continue
        return None
    return current


class HttpJsonProviderBackend:
    def __init__(self, spec: ProviderSpec, cache_dir: Path) -> None:
        self.spec = spec
        self.cache_dir = cache_dir

    def fetch(self, query: dict[str, Any]) -> list[dict[str, Any]]:
        if not self.spec.request.url:
            raise ProviderFetchError(f"Provider {self.spec.name} has no request URL configured.")

        cache_path = self._cache_path(query)
        cached = self._read_cache(cache_path)
        if cached is not None:
            return cached

        payload = self._request(query)
        rows = self._payload_to_rows(payload)
        self._write_cache(cache_path, rows)
        return rows

    def _request(self, query: dict[str, Any]) -> Any:
        try:
            import httpx
        except ImportError as exc:  # pragma: no cover - only triggered when optional deps are missing.
            raise ProviderFetchError("httpx is required for http_json providers.") from exc

        attempt = 0
        last_error: Exception | None = None
        while attempt < self.spec.retry.max_attempts:
            attempt += 1
            try:
                with httpx.Client(timeout=self.spec.request.timeout_seconds) as client:
                    response = client.request(
                        method=self.spec.request.method,
                        url=_substitute(self.spec.request.url, query),
                        params=_substitute(self.spec.request.params, query),
                        headers=_substitute(self.spec.request.headers, query),
                    )
                if response.status_code >= 400:
                    if response.status_code in self.spec.retry.retryable_status_codes and attempt < self.spec.retry.max_attempts:
                        time.sleep(self.spec.retry.backoff_seconds * attempt)
                        continue
                    raise ProviderFetchError(
                        f"Provider {self.spec.name} returned HTTP {response.status_code}."
                    )
                return response.json()
            except Exception as exc:  # pragma: no cover - network paths are not exercised offline.
                last_error = exc
                if attempt >= self.spec.retry.max_attempts:
                    break
                time.sleep(self.spec.retry.backoff_seconds * attempt)
        raise ProviderFetchError(f"Provider {self.spec.name} request failed.") from last_error

    def _payload_to_rows(self, payload: Any) -> list[dict[str, Any]]:
        rows = payload
        if self.spec.request.data_path:
            rows = _extract_path(payload, self.spec.request.data_path)
        if rows is None:
            return []
        if isinstance(rows, list):
            normalized: list[dict[str, Any]] = []
            for row in rows:
                if isinstance(row, dict):
                    normalized.append(row)
                else:
                    normalized.append({"raw": row})
            return normalized
        if isinstance(rows, dict):
            return [rows]
        raise ProviderFetchError(f"Provider {self.spec.name} response payload is not record-shaped.")

    def _cache_path(self, query: dict[str, Any]) -> Path:
        if not self.spec.cache.enabled:
            return self.cache_dir / "__disabled__.json"
        key_fields = self.spec.cache.key_fields or sorted(query)
        cache_key_payload = {
            key: query.get(key)
            for key in key_fields
        }
        digest = hashlib.sha256(
            json.dumps(cache_key_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:16]
        return self.cache_dir / f"{self.spec.name}_{digest}.json"

    def _read_cache(self, path: Path) -> list[dict[str, Any]] | None:
        if not self.spec.cache.enabled or not path.exists():
            return None
        age_seconds = time.time() - path.stat().st_mtime
        if age_seconds > self.spec.cache.ttl_seconds:
            return None
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if isinstance(payload, list):
            return [row for row in payload if isinstance(row, dict)]
        return None

    def _write_cache(self, path: Path, rows: list[dict[str, Any]]) -> None:
        if not self.spec.cache.enabled:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(rows, handle, ensure_ascii=False, indent=2)
