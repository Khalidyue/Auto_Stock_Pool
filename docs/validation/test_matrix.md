# QA Contract Round 3 Test Matrix

## Scope
- Target: provider contract coverage, fixture data quality, edge-case pipeline behavior, CLI smoke, replay stability.
- Frozen core behavior: `strategy_spec.md`, `src/auto_stock_pool/strategy/engine.py`, `src/auto_stock_pool/gate/verifier.py`, `src/auto_stock_pool/orchestration/pipeline.py`.
- Strategy for this round: harden fail-closed behavior, provider adjudication, and operator re-verify closure with minimal public-semantic changes.

## Matrix
| Area | Scenario | Coverage Type | Test File |
|---|---|---|---|
| CLI | `run-daily` baseline succeeds on current fixture set | smoke/integration | `tests/integration/test_cli_smoke.py` |
| CLI | `run-backtest` baseline succeeds on current fixture set | smoke/integration | `tests/integration/test_cli_smoke.py` |
| CLI | `re-verify` succeeds after manual import workflow is available | smoke/integration | `tests/integration/test_cli_smoke.py` |
| CLI | `run-intraday-session` baseline succeeds on replay fixture path | smoke/integration | `tests/integration/test_cli_smoke.py` |
| CLI | `replay-session` preserves deterministic intraday fingerprint | smoke/integration | `tests/integration/test_cli_smoke.py` |
| CLI | `re-evaluate-intraday` succeeds after operator/manual intraday input | smoke/integration | `tests/integration/test_cli_smoke.py` |
| CLI | `record-intraday-action` appends audited operator lifecycle row | smoke/integration | `tests/integration/test_cli_smoke.py` |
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
| Pipeline edge | Missing announcements hard-block the run and emit review artifacts | integration/edge case | `tests/integration/test_pipeline_edge_cases.py` |
| Pipeline edge | Ambiguous effective trade date hard-blocks the affected symbol | integration/edge case | `tests/integration/test_pipeline_edge_cases.py` |
| Pipeline edge | Suspended symbols are excluded from provisional candidates | integration/edge case | `tests/integration/test_pipeline_edge_cases.py` |
| Pipeline edge | Missing capital verification field routes candidate to manual review | integration/edge case | `tests/integration/test_pipeline_edge_cases.py` |
| Pipeline edge | Time-skewed verification rows do not approve candidates | integration/edge case | `tests/integration/test_pipeline_edge_cases.py` |
| Provider fallback | Daily run succeeds when verification provider times out and falls back internally | integration/provider mock | `tests/integration/test_provider_mock_fallbacks.py` |
| Provider fallback | Backtest succeeds when capital provider times out and falls back internally | integration/provider mock | `tests/integration/test_provider_mock_fallbacks.py` |
| Provider health | Capital timeout marks provider degraded and uses fallback | integration/provider health | `tests/integration/test_provider_health_adjudication.py` |
| Provider health | Announcement source conflict fail-closes the run | integration/provider health | `tests/integration/test_provider_health_adjudication.py` |
| Provider health | Real intraday provider timeout suppresses entry outputs and records source-issue decision summary | integration/provider health | `tests/integration/test_intraday_provider_real_mode.py` |
| Provider health | Real intraday source conflict suppresses symbol outputs and requires manual review | integration/provider health | `tests/integration/test_intraday_provider_real_mode.py` |
| Manual review | Manual import followed by `re-verify` updates status correctly | integration/manual review | `tests/integration/test_manual_review_reverify.py` |
| Manual review | Same trade-date rerun remains idempotent and explainable | integration/manual review | `tests/integration/test_manual_review_reverify.py` |
| Operator lifecycle | Manual intraday event import re-evaluates alert path and updates diff artifacts | integration/operator review | `tests/integration/test_intraday_operator_review.py` |
| Operator lifecycle | Operator acknowledge action is reflected in alert status artifact | integration/operator review | `tests/integration/test_intraday_operator_review.py` |
| Operator lifecycle | Operator suppress action blocks same-type output after re-evaluate | integration/operator review | `tests/integration/test_intraday_operator_review.py` |
| Decision output | Same symbol + same alert type is cooldown-suppressed | integration/decision output | `tests/integration/test_intraday_decision_output.py` |
| Decision output | Same type outside cooldown is dedupe-suppressed without escalation | integration/decision output | `tests/integration/test_intraday_decision_output.py` |
| Decision output | Trigger and defense outputs emit only on meaningful state/risk change | integration/decision output | `tests/integration/test_intraday_decision_output.py` |
| Decision output | Recommendations stay aligned with signal state and remain paper-only | integration/decision output | `tests/integration/test_intraday_decision_output.py` |
| Replay baseline | Backtest summary remains stable on shipped fixtures | replay/integration | `tests/replay/test_backtest.py` |
| Replay baseline | Intraday replay preserves fingerprint, decision summary, and decision trace | replay/integration | `tests/replay/test_intraday_replay.py` |

## Risk Types Covered
- Field missingness
- Empty data payloads
- Announcement hard-blocking
- Ambiguous event timing
- Verification time skew
- Suspension filtering
- Provider health degradation
- Unavailable capital verification fields
- Provider timeout with fallback activation
- Cross-source conflict fail-close
- Manual review and re-verify closure
- Idempotent rerun explainability
- Baseline command survivability
- Alert cooldown / dedupe noise reduction
- Suppressed alert audit completeness
- Recommendation / alert / score consistency
- Source-issue downgrade on intraday outputs
- Paper-only guard on semi-auto recommendations
- Operator suppression lifecycle on intraday outputs
- Replay parity for decision outputs
