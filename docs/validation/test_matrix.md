# QA Contract Round 2 Test Matrix

## Scope
- Target: provider contract coverage, fixture data quality, edge-case pipeline behavior, CLI smoke, replay stability.
- Frozen core behavior: `strategy_spec.md`, `src/auto_stock_pool/strategy/engine.py`, `src/auto_stock_pool/gate/verifier.py`, `src/auto_stock_pool/orchestration/pipeline.py`.
- Strategy for this round: add failing-risk coverage around the existing scaffold without changing public behavior.

## Matrix
| Area | Scenario | Coverage Type | Test File |
|---|---|---|---|
| CLI | `run-daily` baseline succeeds on current fixture set | smoke/integration | `tests/integration/test_cli_smoke.py` |
| CLI | `run-backtest` baseline succeeds on current fixture set | smoke/integration | `tests/integration/test_cli_smoke.py` |
| Source contract | Universe fixture exposes canonical columns and unique symbols | contract | `tests/contract/test_source_contracts.py` |
| Source contract | Fundamentals fixture exposes canonical fields and unique `(symbol, report_period)` pairs | contract | `tests/contract/test_source_contracts.py` |
| Source contract | Market fixture exposes canonical columns and monotonic per-symbol dates | contract | `tests/contract/test_source_contracts.py` |
| Source contract | Verification import fixture exposes required gate columns | contract | `tests/contract/test_source_contracts.py` |
| Data quality | Calendar rows are ordered open sessions | contract/data quality | `tests/contract/test_data_quality_contracts.py` |
| Data quality | Verification session date does not precede selection date | contract/data quality | `tests/contract/test_data_quality_contracts.py` |
| Data quality | Capital fixture numeric fields are parseable | contract/data quality | `tests/contract/test_data_quality_contracts.py` |
| Data quality | Market history is long enough for MA windows on the baseline trade date | contract/data quality | `tests/contract/test_data_quality_contracts.py` |
| Data quality | Announcement symbols align with fundamentals symbols | contract/data quality | `tests/contract/test_data_quality_contracts.py` |
| Pipeline edge | Empty verification import keeps all provisional candidates pending and produces no orders | integration/edge case | `tests/integration/test_pipeline_edge_cases.py` |
| Pipeline edge | Missing announcements do not crash the current pipeline | integration/edge case | `tests/integration/test_pipeline_edge_cases.py` |
| Pipeline edge | Suspended symbols are excluded from provisional candidates | integration/edge case | `tests/integration/test_pipeline_edge_cases.py` |
| Pipeline edge | Missing capital verification field routes candidate to manual review | integration/edge case | `tests/integration/test_pipeline_edge_cases.py` |
| Pipeline edge | Time-skewed verification rows do not approve candidates | integration/edge case | `tests/integration/test_pipeline_edge_cases.py` |
| Provider fallback | Daily run succeeds when verification provider times out and falls back internally | integration/provider mock | `tests/integration/test_provider_mock_fallbacks.py` |
| Provider fallback | Backtest succeeds when capital provider times out and falls back internally | integration/provider mock | `tests/integration/test_provider_mock_fallbacks.py` |
| Replay baseline | Backtest summary remains stable on shipped fixtures | replay/integration | `tests/replay/test_backtest.py` |

## Risk Types Covered
- Field missingness
- Empty data payloads
- Verification time skew
- Suspension filtering
- Missing announcements
- Unavailable capital verification fields
- Provider timeout with fallback activation
- Baseline command survivability
