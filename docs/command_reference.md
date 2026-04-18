# Command Reference

## Scope
本文件只记录当前仓库真实实现的 CLI、profile、event-source 和 runtime output contract，不记录 README 里没有落实到代码的理论命令。

## Repo-Truth Summary
- 当前真实可用的主 CLI 命令是 `8` 条。
- 当前稳定默认路径是 `dev + replay/local fixtures`。
- 当前最保守的 real path 是 `intraday_real_canary + --event-source real`，但它只是 canary，不是 fully-live。
- 当前所有路径仍然是 `paper-only`。

## Command Index
| Command | Purpose | Status |
|---|---|---|
| `run-daily` | 日频候选池主流程 | Stable default |
| `run-backtest` | 日频回测/回放 | Stable default |
| `re-verify` | 手工补数后重跑日频核验 | Stable default |
| `build-premarket-seed` | 生成盘前 session seed | Stable default |
| `run-intraday-session` | 跑盘中会话 | Stable default with `replay`; Canary-only with `real` |
| `replay-session` | 用同一 seed 和事件流重放盘中会话 | Stable default |
| `re-evaluate-intraday` | 合并 manual inputs/operator actions 后重评估 | Stable default |
| `record-intraday-action` | 追加审计型 operator action | Stable default |

## Commands
### `run-daily`
Purpose:
- 跑日频主流程，生成 provisional / verified / rejected candidates、manual review queue 和 paper preview。

Key parameters:
- Required:
  - `--trade-date`
- Important optional:
  - `--verification-session-date`
  - `--profile`
  - `--base-dir`

Example:

```powershell
python run.py run-daily --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

Main outputs:
- `runtime/raw/*`
- `runtime/normalized/*`
- `runtime/features/technical_YYYYMMDD.json`
- `runtime/candidates/provisional_candidates_YYYYMMDD.json|md`
- `runtime/candidates/verified_candidates_YYYYMMDD.json|md`
- `runtime/candidates/rejected_candidates_YYYYMMDD.csv`
- `runtime/dry_run/paper_orders_YYYYMMDD.json`
- `runtime/reviews/manual_review_queue_YYYYMMDD.json|md|csv`
- `runtime/reviews/manual_review_transition_YYYYMMDD_YYYYMMDD.json|md`
- `runtime/manifests/run_manifest_YYYYMMDD.json`
- `runtime/manifests/provider_health_YYYYMMDD.json`
- `runtime/logs/provider_health_YYYYMMDD.jsonl`
- `runtime/logs/run_summaries/run-daily_<trade-date>_<verification-date>.json`

Status:
- Stable default

### `run-backtest`
Purpose:
- 跑日频 backtest / replay。

Key parameters:
- Required:
  - `--start-date`
  - `--end-date`
- Important optional:
  - `--profile`
  - `--base-dir`

Example:

```powershell
python run.py run-backtest --base-dir . --profile dev --start-date 2026-04-17 --end-date 2026-04-17
```

Main outputs:
- `runtime/backtests/backtest_YYYYMMDD_YYYYMMDD.json`
- `runtime/logs/run_summaries/run-backtest_<start-date>_<end-date>.json`

Status:
- Stable default

### `re-verify`
Purpose:
- 在 verification/manual 数据更新后，按同一 trade date/session date 重跑日频核验。

Key parameters:
- Required:
  - `--trade-date`
  - `--verification-session-date`
- Important optional:
  - `--profile`
  - `--base-dir`

Example:

```powershell
python run.py re-verify --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

Main outputs:
- 与 `run-daily` 相同
- 重点额外看：
  - `runtime/reviews/manual_review_transition_YYYYMMDD_YYYYMMDD.json|md`

Status:
- Stable default

### `build-premarket-seed`
Purpose:
- 从日频结果构建盘前 session seed。

Key parameters:
- Required:
  - `--trade-date`
- Important optional:
  - `--verification-session-date`
  - `--profile`
  - `--base-dir`

Example:

```powershell
python run.py build-premarket-seed --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

Main outputs:
- `runtime/candidates/session_seed_YYYYMMDD.json|md`
- `runtime/logs/run_summaries/build-premarket-seed_<trade-date>_<verification-date>.json`

Status:
- Stable default

### `run-intraday-session`
Purpose:
- 跑盘中事件驱动会话。

Key parameters:
- Required:
  - `--trade-date`
- Important optional:
  - `--verification-session-date`
  - `--profile`
  - `--base-dir`
  - `--event-path`
  - `--event-source {profile,replay,real}`

Example:

```powershell
python run.py run-intraday-session --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --event-source replay
```

Canary example:

```powershell
python run.py run-intraday-session --base-dir . --profile intraday_real_canary --trade-date 2026-04-17 --verification-session-date 2026-04-20 --event-source real
```

Main outputs:
- `runtime/replay/intraday/canonical_intraday_events_YYYYMMDD.jsonl`
- `runtime/replay/intraday/event_audit_YYYYMMDD.json`
- `runtime/replay/intraday/session_frames_YYYYMMDD.jsonl`
- `runtime/replay/intraday/session_alerts_YYYYMMDD.json`
- `runtime/replay/intraday/suppressed_alerts_YYYYMMDD.json`
- `runtime/replay/intraday/session_recommendations_YYYYMMDD.json`
- `runtime/replay/intraday/session_attribution_YYYYMMDD.json`
- `runtime/replay/intraday/decision_summary_YYYYMMDD.json`
- `runtime/reviews/intraday/*`
- `runtime/manifests/intraday_session_manifest_YYYYMMDD.json`
- `runtime/manifests/intraday_provider_health_YYYYMMDD.json`
- `runtime/logs/intraday_session_YYYYMMDD.jsonl`
- `runtime/logs/run_summaries/run-intraday-session_<trade-date>.json`

Status:
- Stable default when `--event-source replay`
- Canary-only when `--event-source real`

### `replay-session`
Purpose:
- 用相同 seed 和事件流重放盘中会话。

Key parameters:
- Required:
  - `--trade-date`
- Important optional:
  - `--verification-session-date`
  - `--profile`
  - `--base-dir`
  - `--event-path`
  - `--event-source {profile,replay,real}`

Example:

```powershell
python run.py replay-session --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --event-source replay
```

Main outputs:
- 与 intraday replay artifacts 相同
- 如果未提供 `--event-path` 且 canonical replay log 已存在，会优先读取：
  - `runtime/replay/intraday/canonical_intraday_events_YYYYMMDD.jsonl`

Status:
- Stable default

### `re-evaluate-intraday`
Purpose:
- 合并 baseline event stream、manual events、manual overrides、operator actions 后重新评估盘中结果。

Key parameters:
- Required:
  - `--trade-date`
- Important optional:
  - `--verification-session-date`
  - `--profile`
  - `--base-dir`
  - `--event-path`
  - `--action-path`
  - `--manual-event-path`
  - `--manual-override-path`

Example:

```powershell
python run.py re-evaluate-intraday --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

Main outputs:
- `runtime/reviews/intraday/manual_replay_input_YYYYMMDD.jsonl`
- `runtime/replay/intraday/manual_re_evaluated_events_YYYYMMDD.jsonl`
- `runtime/replay/intraday/manual_re_evaluated_event_audit_YYYYMMDD.json`
- `runtime/replay/intraday/manual_re_evaluated_frames_YYYYMMDD.jsonl`
- `runtime/replay/intraday/manual_re_evaluated_alerts_YYYYMMDD.json`
- `runtime/replay/intraday/manual_re_evaluated_suppressed_alerts_YYYYMMDD.json`
- `runtime/replay/intraday/manual_re_evaluated_recommendations_YYYYMMDD.json`
- `runtime/replay/intraday/manual_re_evaluated_attribution_YYYYMMDD.json`
- `runtime/replay/intraday/manual_re_evaluated_decision_summary_YYYYMMDD.json`
- `runtime/manifests/manual_re_evaluated_manifest_YYYYMMDD.json`
- 刷新后的 `runtime/reviews/intraday/*`
- `runtime/logs/run_summaries/re-evaluate-intraday_<trade-date>.json`

Status:
- Stable default

### `record-intraday-action`
Purpose:
- 追加可审计的 operator action。

Key parameters:
- Required:
  - `--trade-date`
  - `--operator-id`
  - `--action-type`
  - `--symbol`
  - `--event-time`
  - `--alert-tier`
  - `--reason-code`
  - `--source-ref`
- Important optional:
  - `--verification-session-date`
  - `--profile`
  - `--base-dir`
  - `--note`

Example:

```powershell
python run.py record-intraday-action --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --operator-id desk-1 --action-type acknowledge_alert --symbol SZSE.002463 --event-time 2026-04-17T09:35:00+08:00 --alert-tier trigger --reason-code OPERATOR_CONFIRMED_BREAKOUT --source-ref operator_note:desk-1
```

Main outputs:
- `runtime/reviews/intraday/operator_actions_YYYYMMDD.jsonl`
- `runtime/reviews/intraday/operator_action_receipt_YYYYMMDD_<action_id>.json`
- `runtime/logs/run_summaries/record-intraday-action_<trade-date>_<action_id>.json`

Status:
- Stable default

## Profiles
### `dev`
- Real role:
  - 默认稳定 profile
- Exact repo overrides:
  - `alerts.min_candidates_warn: 1`
  - `strategy.scoring.top_n_max: 10`
- Use it for:
  - 离线日常使用
  - replay baseline
  - operator rehearsal

### `intraday_real_canary`
- Real role:
  - real-source canary only
- Exact repo overrides:
  - `intraday.session.event_source_mode: real`
  - `sources.intraday_events.primary: provider_ref:eastmoney_intraday_minute_http`
  - `sources.intraday_events.secondary: disabled`
  - `sources.intraday_events.manual_import: provider_ref:manual_intraday_events_import`
- Use it for:
  - 最保守 shadow-run
- Do not assume:
  - 它已经 fully-live

### `prod`
- Real role:
  - config-defined storage mirror profile
- Exact repo overrides:
  - `alerts.min_candidates_warn: 3`
  - `runtime.storage.enable_parquet_mirror: true`
  - `runtime.storage.enable_duckdb_catalog: true`
- Use it for:
  - 只有在你明确知道环境支持 parquet/duckdb 时
- Notes:
  - 仍然是 paper-only
  - 当前 repo 内没有成熟实际操作证据，`需要人工确认`

## Event-Source Switching Rules
### `profile`
- 作用：
  - 使用 profile 里的 `intraday.session.event_source_mode`

### `replay`
- 作用：
  - 强制走本地事件文件 / canonical replay log

### `real`
- 作用：
  - 走 `ProviderChain("intraday_events")`
- Important limitation:
  - 如果 real source 读不到事件，且 `allow_replay_fallback_on_error=true`，系统可以 fallback 到 replay
- Operator meaning:
  - 这条路径是 canary，不是 fully-live

## CLI Overrides Profile Defaults
- `--base-dir`
  - 覆盖整个配置根目录和 runtime 根目录
- `--event-source`
  - 覆盖 profile 的 `intraday.session.event_source_mode`
- `--event-path`
  - 覆盖 replay fixture/template 或 canonical replay 路径
- `--action-path`
  - 覆盖 operator action log 的默认路径模板
- `--manual-event-path`
  - 覆盖 manual event import 的默认路径模板
- `--manual-override-path`
  - 覆盖 manual override 的默认路径模板

These are YAML-only:
- strategy thresholds
- execution mode
- provider registry / provider enabled state

## Minimum Daily Use Checklist
1. `run-daily`
2. 查看 `runtime/reviews/manual_review_queue_YYYYMMDD.md`
3. 如有补数，执行 `re-verify`
4. `build-premarket-seed`
5. `run-intraday-session --event-source replay`
6. 查看 `decision_summary`、`session_alerts`、`suppressed_alerts`、`operator_queue`、`intraday_provider_health`
7. `replay-session`
8. 如需人工处理，执行 `record-intraday-action`
9. 如有 manual inputs 或 operator actions，执行 `re-evaluate-intraday`

## Stable vs Canary Notes
- `dev + replay` 是当前最稳定的默认使用路径。
- `intraday_real_canary + real` 是当前最保守的 shadow-run 路径。
- `intraday_real_canary` 不应被写成稳定主路径。
- real/canary 路径最重要的限制是：
  - provider disabled-by-default
  - degraded/fallback 行为是内建的
  - run-summary traceability 弱于 checkpoint/registry traceability

## Current Implementation / Documentation Mismatches
- `README.md` 只写了 `run-daily` 和 `run-backtest`，但实现里真实存在 8 条 CLI 命令。
- `docs/command_reference.md` 在本次整理前并不存在。
- `re-evaluate-intraday` 当前会生成 `re-evaluate-intraday_<trade-date>.json`，但其中 `job_name` 实际写成了 `replay-session`。
- `run-intraday-session_<trade-date>.json`、`replay-session_<trade-date>.json`、`re-evaluate-intraday_<trade-date>.json` 这些 same-day summary 文件名都不编码 profile 和 event-source，可能被后续同日运行覆盖。
- `intraday_real_canary` 容易被误读为“可直接跑 real provider 的稳定路径”，但当前真实实现仍然是 canary-only。

## Source Of Truth
- CLI:
  - `src/auto_stock_pool/app/cli.py`
- Jobs and output paths:
  - `src/auto_stock_pool/app/jobs.py`
- Profile loading:
  - `src/auto_stock_pool/config/loader.py`
- Event source behavior:
  - `src/auto_stock_pool/intraday/events/source_reader.py`
- Runtime examples:
  - `runtime/logs/run_summaries/*.json`
  - `runtime/manifests/run_registry.json`
  - `runtime/manifests/checkpoints/*.json`

## Local GUI
- Local dashboard entrypoint:
  - `python -m auto_stock_pool.gui.app --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --host 127.0.0.1 --port 8000`
- Status:
  - local operator console only
  - not a replacement for the 8 CLI commands
  - wraps the same job functions in `src/auto_stock_pool/app/jobs.py`
- GUI-triggerable jobs:
  - `run-daily`
  - `run-backtest`
  - `re-verify`
  - `build-premarket-seed`
  - `run-intraday-session`
  - `replay-session`
  - `record-intraday-action`
  - `re-evaluate-intraday`
- GUI-only control surface:
  - local monitor start/stop for periodic `run-intraday-session`
- Safety boundary:
  - still `paper-only`
  - no broker integration
  - `event_source=real` should be treated as canary-only and paired with `intraday_real_canary`
