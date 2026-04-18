from __future__ import annotations

from unittest.mock import patch
import unittest

import yaml

from tests.test_support import read_json, temporary_workspace, write_jsonl

from auto_stock_pool.app.jobs import run_intraday_session_job
from auto_stock_pool.providers.models import ProviderFetchError


def _read_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _write_yaml(path, payload):
    path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")


class IntradayProviderRealModeIntegrationTest(unittest.TestCase):
    def test_real_provider_timeout_falls_back_to_replay_and_marks_degraded(self) -> None:
        with temporary_workspace() as workspace:
            self._enable_real_intraday_provider(workspace)
            with patch(
                "auto_stock_pool.providers.http_json.HttpJsonProviderBackend.fetch",
                side_effect=ProviderFetchError("timeout while fetching intraday minute bars"),
            ):
                result = run_intraday_session_job(
                    base_dir=workspace,
                    profile="intraday_real_canary",
                    trade_date="2026-04-17",
                    verification_session_date="2026-04-20",
                    event_source="real",
                )

            provider_health = read_json(workspace / "runtime" / "manifests" / "intraday_provider_health_20260417.json")
            canonical_events = (workspace / "runtime" / "replay" / "intraday" / "canonical_intraday_events_20260417.jsonl")
            canonical_events_exists = canonical_events.exists()
            decision_summary = read_json(workspace / "runtime" / "reviews" / "intraday" / "decision_summary_20260417.json")

        self.assertEqual(result.manifest.status.value, "DEGRADED")
        self.assertTrue(canonical_events_exists)
        self.assertEqual(provider_health["intraday_events"]["state"], "degraded")
        self.assertTrue(provider_health["intraday_events"]["fallback_used"])
        self.assertIn("REPLAY_FALLBACK_USED", provider_health["intraday_events"]["reason_codes"])
        self.assertTrue(all(alert.alert_tier.value != "trigger" for alert in result.alerts))
        self.assertGreaterEqual(len(result.suppressed_alerts), 1)
        self.assertGreaterEqual(decision_summary["source_issue_suppressed_count"], 1)

    def test_real_provider_conflict_requires_manual_review_and_suppresses_symbol_alerts(self) -> None:
        with temporary_workspace() as workspace:
            self._configure_conflicting_intraday_chain(workspace)
            result = run_intraday_session_job(
                base_dir=workspace,
                profile="intraday_real_canary",
                trade_date="2026-04-17",
                verification_session_date="2026-04-20",
                event_source="real",
            )
            provider_health = read_json(workspace / "runtime" / "manifests" / "intraday_provider_health_20260417.json")

        self.assertEqual(result.manifest.status.value, "DEGRADED")
        self.assertEqual(provider_health["intraday_events"]["state"], "degraded")
        self.assertTrue(provider_health["intraday_events"]["manual_review_required"])
        self.assertIn("SZSE.002463", provider_health["intraday_events"]["symbol_states"])
        self.assertNotIn("SZSE.002463 entered TRIGGERED", result.manifest.alerts)
        self.assertTrue(any("SOURCE_HEALTH_SUPPRESSED" in alert.reason_codes for alert in result.suppressed_alerts))

    def _enable_real_intraday_provider(self, workspace):
        providers_path = workspace / "configs" / "providers.yaml"
        providers = _read_yaml(providers_path)
        providers["providers"]["eastmoney_intraday_minute_http"]["enabled"] = True
        _write_yaml(providers_path, providers)

    def _configure_conflicting_intraday_chain(self, workspace):
        primary_path = workspace / "runtime" / "manual" / "intraday_primary.jsonl"
        secondary_path = workspace / "runtime" / "manual" / "intraday_secondary.jsonl"
        rows = [
            {
                "event_id": "evt-real-1",
                "trade_date": "2026-04-17",
                "symbol": "SZSE.002463",
                "event_time": "2026-04-17T09:35:00+08:00",
                "ingest_time": "2026-04-17T09:35:05+08:00",
                "event_type": "minute_bar",
                "last_price": 37.10,
                "reference_price": 34.80,
                "volume_ratio": 2.1,
                "turnover_pct": 1.6,
                "flow_strength": 0.72,
                "breakout_confirmed": True,
                "source": "primary_intraday_local",
            }
        ]
        conflicting_rows = [{**rows[0], "last_price": 36.40, "source": "secondary_intraday_local"}]
        write_jsonl(primary_path, rows)
        write_jsonl(secondary_path, conflicting_rows)

        providers_path = workspace / "configs" / "providers.yaml"
        providers = _read_yaml(providers_path)
        providers["providers"]["primary_intraday_local"] = {
            "capability": "intraday_events",
            "kind": "local_file",
            "schema": "canonical_intraday_events_v1",
            "enabled": True,
            "options": {"path": str(primary_path)},
        }
        providers["providers"]["secondary_intraday_local"] = {
            "capability": "intraday_events",
            "kind": "local_file",
            "schema": "canonical_intraday_events_v1",
            "enabled": True,
            "options": {"path": str(secondary_path)},
        }
        _write_yaml(providers_path, providers)

        sources_path = workspace / "configs" / "profiles" / "intraday_real_canary.yaml"
        profile_payload = _read_yaml(sources_path)
        profile_payload["sources"]["intraday_events"]["primary"] = {
            "kind": "provider_ref",
            "path": "primary_intraday_local",
        }
        profile_payload["sources"]["intraday_events"]["secondary"] = {
            "kind": "provider_ref",
            "path": "secondary_intraday_local",
        }
        profile_payload["sources"]["intraday_events"]["manual_import"] = {"kind": "disabled"}
        _write_yaml(sources_path, profile_payload)


if __name__ == "__main__":
    unittest.main()
