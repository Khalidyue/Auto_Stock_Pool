from __future__ import annotations

from unittest.mock import patch
import unittest

import yaml

from tests.test_support import read_json, temporary_workspace, write_json

from auto_stock_pool.app.jobs import run_daily_job
from auto_stock_pool.providers.models import ProviderFetchError


def _read_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _write_yaml(path, payload):
    path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")


class ProviderHealthAdjudicationIntegrationTest(unittest.TestCase):
    def test_provider_timeout_uses_fallback_and_marks_degraded(self) -> None:
        with temporary_workspace() as workspace:
            self._configure_capital_timeout_chain(workspace)
            with patch(
                "auto_stock_pool.providers.http_json.HttpJsonProviderBackend.fetch",
                side_effect=ProviderFetchError("timeout while fetching capital flow"),
            ):
                result = run_daily_job(
                    base_dir=workspace,
                    profile="dev",
                    trade_date="2026-04-17",
                    verification_session_date="2026-04-20",
                )

            provider_health = read_json(workspace / "runtime" / "manifests" / "provider_health_20260417.json")

        self.assertEqual(provider_health["capital_flow"]["state"], "degraded")
        self.assertTrue(provider_health["capital_flow"]["fallback_used"])
        attempts = provider_health["capital_flow"]["attempts"]
        self.assertIn("PROVIDER_TIMEOUT", attempts[0]["reason_codes"])
        self.assertEqual(len(result.approved_candidates), 1)

    def test_provider_conflict_blocks_announcements_without_silent_pass(self) -> None:
        with temporary_workspace() as workspace:
            self._configure_announcement_conflict_chain(workspace)
            result = run_daily_job(
                base_dir=workspace,
                profile="dev",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
            )
            provider_health = read_json(workspace / "runtime" / "manifests" / "provider_health_20260417.json")
            review_payload = read_json(workspace / "runtime" / "reviews" / "manual_review_queue_20260417.json")

        self.assertEqual(len(result.approved_candidates), 0)
        self.assertEqual(provider_health["announcements"]["state"], "conflicting")
        self.assertTrue(provider_health["announcements"]["fail_closed"])
        self.assertTrue(review_payload["announcement_gate"]["block_all"])

    def _configure_capital_timeout_chain(self, workspace):
        sources_path = workspace / "configs" / "sources.yaml"
        sources = _read_yaml(sources_path)
        sources["capital_flow"] = {
            "primary": {"kind": "provider_ref", "path": "timeout_capital_http"},
            "secondary": {"kind": "provider_ref", "path": "fallback_capital_local"},
            "manual_import": {"kind": "disabled"},
        }
        _write_yaml(sources_path, sources)

        providers_path = workspace / "configs" / "providers.yaml"
        providers = _read_yaml(providers_path)
        providers["providers"]["timeout_capital_http"] = {
            "capability": "capital_flow",
            "kind": "http_json",
            "schema": "eastmoney_capital_flow_v1",
            "enabled": True,
            "request": {"url": "https://example.invalid/capital", "data_path": "data.list"},
        }
        providers["providers"]["fallback_capital_local"] = {
            "capability": "capital_flow",
            "kind": "local_file",
            "schema": "canonical_capital_flow_v1",
            "enabled": True,
            "options": {"path": "tests/fixtures/source/capital_flow.csv"},
        }
        _write_yaml(providers_path, providers)

    def _configure_announcement_conflict_chain(self, workspace):
        primary_path = workspace / "runtime" / "manual" / "announcements_primary.json"
        secondary_path = workspace / "runtime" / "manual" / "announcements_secondary.json"
        primary_path.parent.mkdir(parents=True, exist_ok=True)
        base_rows = read_json(workspace / "tests" / "fixtures" / "source" / "announcements.json")
        conflict_rows = list(base_rows)
        conflict_rows[0] = {**conflict_rows[0], "effective_trade_date": "2026-04-18"}
        write_json(primary_path, base_rows)
        write_json(secondary_path, conflict_rows)

        sources_path = workspace / "configs" / "sources.yaml"
        sources = _read_yaml(sources_path)
        sources["announcements"] = {
            "primary": {"kind": "provider_ref", "path": "primary_announcements_local"},
            "secondary": {"kind": "provider_ref", "path": "secondary_announcements_local"},
            "manual_import": {"kind": "disabled"},
        }
        _write_yaml(sources_path, sources)

        providers_path = workspace / "configs" / "providers.yaml"
        providers = _read_yaml(providers_path)
        providers["providers"]["primary_announcements_local"] = {
            "capability": "announcements",
            "kind": "local_file",
            "schema": "canonical_announcements_v1",
            "enabled": True,
            "options": {"path": str(primary_path)},
        }
        providers["providers"]["secondary_announcements_local"] = {
            "capability": "announcements",
            "kind": "local_file",
            "schema": "canonical_announcements_v1",
            "enabled": True,
            "options": {"path": str(secondary_path)},
        }
        _write_yaml(providers_path, providers)


if __name__ == "__main__":
    unittest.main()
