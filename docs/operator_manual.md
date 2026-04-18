# Operator Manual

## What This Project Can And Cannot Do Now
### Can Do
- 配置驱动地跑日频候选池。
- 对次日二次核验数据做 fail-closed 审核。
- 生成盘前 watchlist seed。
- 运行 intraday replay / session / re-evaluate。
- 记录 operator actions，并把人工输入纳入可审计重评估。
- 生成 paper/mock order preview。

### Cannot Do
- 不能自动接入真实交易。
- 不能把 `intraday_real_canary` 当成 fully-live 主路径。
- 不能把 replay fallback 当成真实分钟源成功。
- 不能绕过缺失或冲突的 verification 数据直接 auto-pass。

## Stable Default Paths vs Canary Paths
### Stable Default Paths
- `dev` profile
  - 默认稳定路径。
  - 日频走本地 fixtures。
  - intraday 默认走 replay/local file。
- `replay`
  - 最安全的 intraday 验证路径。
  - 适合排查状态机、产物一致性、operator rehearsal。

### Canary Paths
- `intraday_real_canary`
  - 只适合小流量真实盯盘 canary。
  - 仍然是 `paper-only`。
  - 真实 source 出问题时可能 degraded，且可能 fallback 到 replay。
- `prod`
  - 当前只看到配置层定义。
  - 主要是 storage mirror 选项，不代表 live readiness。
  - `需要人工确认` 当前环境是否真的在按该 profile 运行。

## Modes And When To Use Them
| Mode | What It Is For | Use It When | Do Not Assume |
|---|---|---|---|
| `dev` | 默认离线稳定路径 | 日常演练、自测、文档流程复核 | 它代表真实 source readiness |
| `replay` | 最安全 intraday 基线路径 | 做基线、比对、解释差异 | 它能暴露真实 provider 问题 |
| `intraday_real_canary` | 小流量 real-source canary | 做最保守 shadow-run | 它已经 fully-live |
| `prod` | config-defined storage mirror profile | 只有在你明确知道环境支持时 | 它已经有 repo 内成熟操作证据 |

## Common Commands Overview
| Command | Typical Use |
|---|---|
| `python run.py run-daily ...` | 跑日频候选池主流程 |
| `python run.py re-verify ...` | 手工补数后重跑核验 |
| `python run.py build-premarket-seed ...` | 生成盘前 watchlist seed |
| `python run.py run-intraday-session ...` | 跑盘中会话 |
| `python run.py replay-session ...` | 用 canonical replay log 重放盘中结果 |
| `python run.py record-intraday-action ...` | 记录 operator action |
| `python run.py re-evaluate-intraday ...` | 合并 manual inputs 后重评估 |
| `python run.py run-backtest ...` | 跑日频 backtest |

## Daily Operator Flow
### 1. Run Daily Candidate Pipeline
先跑：

```powershell
python run.py run-daily --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

先看这些输出：
- `runtime/candidates/provisional_candidates_YYYYMMDD.json|md`
- `runtime/candidates/verified_candidates_YYYYMMDD.json|md`
- `runtime/candidates/rejected_candidates_YYYYMMDD.csv`
- `runtime/dry_run/paper_orders_YYYYMMDD.json`
- `runtime/reviews/manual_review_queue_YYYYMMDD.json|md`

### 2. Inspect Manual Review Queue
如果 `manual_review_queue` 里还有 unresolved 项，先不要进入真实 canary。

重点看：
- `runtime/reviews/manual_review_queue_YYYYMMDD.md`
- `runtime/reviews/manual_review_transition_YYYYMMDD_YYYYMMDD.md`

典型信号：
- `VERIFICATION_RECORD_MISSING`
- verification 字段缺失
- conflicting / stale verification

### 3. Re-Verify After Manual Data Changes
如果你补了 verification/manual 数据，执行：

```powershell
python run.py re-verify --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

什么时候需要 `re-verify`
- 修改了 verification import 数据。
- 需要确认 pending/manual review 是否已被解决。
- 想看 transition 计数是否从 `still_pending` 变成 `resolved_approved` 或 `resolved_rejected`。

### 4. Build Premarket Seed
执行：

```powershell
python run.py build-premarket-seed --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

重点看：
- `runtime/candidates/session_seed_YYYYMMDD.json`
- `runtime/candidates/session_seed_YYYYMMDD.md`

要确认：
- watchlist 大小是否合理
- `core` / `observe` 分层是否符合预期
- 是否还有本不该进入盘中的 pending/manual review 名字

### 5. Run Intraday Baseline First
先跑 replay baseline：

```powershell
python run.py run-intraday-session --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --event-source replay
```

然后再跑：

```powershell
python run.py replay-session --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

为什么先跑 replay
- 这是当前最稳定的默认基线。
- 它能先确认 state machine、decision output、artifacts 没坏。
- 后续 real canary 必须拿它做对照。

### 6. Inspect Alerts, Recommendations, Decision Summary
按这个顺序看：
- `runtime/reviews/intraday/decision_summary_YYYYMMDD.md`
- `runtime/reviews/intraday/session_alerts_YYYYMMDD.md`
- `runtime/reviews/intraday/session_recommendations_YYYYMMDD.md`
- `runtime/reviews/intraday/suppressed_alerts_YYYYMMDD.md`
- `runtime/reviews/intraday/operator_queue_YYYYMMDD.md`
- `runtime/reviews/intraday/alert_status_YYYYMMDD.md`
- `runtime/manifests/intraday_provider_health_YYYYMMDD.json`

### 7. Record Operator Action When Needed
如果某个 alert 需要 desk judgement，执行：

```powershell
python run.py record-intraday-action --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --operator-id desk-1 --action-type acknowledge_alert --symbol SZSE.002463 --event-time 2026-04-17T09:35:00+08:00 --alert-tier trigger --reason-code OPERATOR_CONFIRMED_BREAKOUT --source-ref operator_note:desk-1
```

动作会写到：
- `runtime/reviews/intraday/operator_actions_YYYYMMDD.jsonl`
- `runtime/reviews/intraday/operator_action_receipt_YYYYMMDD_<action_id>.json`

### 8. Re-Evaluate After Manual Inputs Or Operator Action
如果你追加了 manual event、manual override、或 operator action，执行：

```powershell
python run.py re-evaluate-intraday --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

什么时候需要 `re-evaluate-intraday`
- 新增了 manual event import。
- 新增了 manual override。
- 记录了 operator action，想刷新 alert status / queue / diff。
- 想把 false positive / false negative 的解释固化成审计产物。

## How To Read Outputs
### Session Seed
- Path:
  - `runtime/candidates/session_seed_YYYYMMDD.json`
  - `runtime/candidates/session_seed_YYYYMMDD.md`
- 看什么：
  - watchlist 大小
  - `core` / `observe`
  - `APPROVED` / `PENDING_SECONDARY`

### Canonical Intraday Events
- Path:
  - `runtime/replay/intraday/canonical_intraday_events_YYYYMMDD.jsonl`
- 看什么：
  - 最终进入 intraday pipeline 的 canonical 事件流
  - replay baseline 和 real canary 的比对基线

### Event Audit
- Path:
  - `runtime/replay/intraday/event_audit_YYYYMMDD.json`
- 看什么：
  - 哪些事件被 accepted
  - 哪些事件因 stale、midday、out-of-order、session boundary 被 rejected

### Session Frames
- Path:
  - `runtime/replay/intraday/session_frames_YYYYMMDD.jsonl`
- 看什么：
  - 每个事件边界下的状态迁移、score、alert decision、recommendation

### Session Alerts
- Path:
  - `runtime/reviews/intraday/session_alerts_YYYYMMDD.json|md`
- 看什么：
  - 实际发出的 outward-facing alerts

### Suppressed Alerts
- Path:
  - `runtime/reviews/intraday/suppressed_alerts_YYYYMMDD.json|md`
- 看什么：
  - 为什么 alert 候选没有发出
  - 常见原因包括 `NO_ALERT_CANDIDATE`、`ALERT_DEDUPE_SUPPRESSED`、`SOURCE_HEALTH_SUPPRESSED`

### Session Recommendations
- Path:
  - `runtime/reviews/intraday/session_recommendations_YYYYMMDD.json|md`
- 看什么：
  - 当前 paper-only 建议
  - 它和 alert/state/score 是否一致

### Decision Summary
- Path:
  - `runtime/reviews/intraday/decision_summary_YYYYMMDD.json|md`
- 看什么：
  - `candidate_alert_count_before_policy`
  - `emitted_alert_count_after_policy`
  - `suppressed_alert_count`
  - `cooldown_suppressed_count`
  - `dedupe_suppressed_count`
  - `source_issue_suppressed_count`
  - `operator_suppressed_count`

### Provider Health
- Day pipeline:
  - `runtime/manifests/provider_health_YYYYMMDD.json`
  - `runtime/logs/provider_health_YYYYMMDD.jsonl`
- Intraday:
  - `runtime/manifests/intraday_provider_health_YYYYMMDD.json`
  - `runtime/logs/intraday_provider_health_YYYYMMDD.jsonl`
- 看什么：
  - `state`
  - `fallback_used`
  - `manual_review_required`
  - `fail_closed`
  - `reason_codes`

### Operator Queue
- Path:
  - `runtime/reviews/intraday/operator_queue_YYYYMMDD.json|md`
- 看什么：
  - `SUPPRESSED`
  - `DOWNGRADED`
  - `PENDING_INPUT`
  - `MANUAL_REVIEW_REQUIRED`

### Logs And Manifests
- Path:
  - `runtime/logs/run_summaries/*.json`
  - `runtime/manifests/run_registry.json`
  - `runtime/manifests/latest_runs.json`
  - `runtime/manifests/checkpoints/*.json`
  - `runtime/manifests/artifact_catalog.json`
- 用途：
  - 确认这次 run 实际用了哪个 profile 和 source
  - 确认是否被后续同日运行覆盖

## Most Conservative Real Trial Order
1. 先跑测试：

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

2. 跑 `run-daily`，并且必须带 `--verification-session-date`。
3. 看 `manual_review_queue`，把 unresolved verification 问题先收敛。
4. 跑 `build-premarket-seed`，把 watchlist 压到 `2-5` 个名字。
5. 跑 replay baseline：

```powershell
python run.py run-intraday-session --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --event-source replay
python run.py replay-session --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20
```

6. 检查 intraday artifacts 完整性。
7. 只有在 baseline 正常时，才跑 real canary：

```powershell
python run.py run-intraday-session --profile intraday_real_canary --trade-date 2026-04-17 --verification-session-date 2026-04-20 --event-source real
```

8. 用 provider health、event audit、queue 和 replay 差异解释结果。

## Troubleshooting
### Why Was No Alert Emitted
- 先看 `suppressed_alerts_YYYYMMDD.md`。
- 再看 `decision_summary_YYYYMMDD.md` 里的 suppression 计数。
- 再看 `event_audit_YYYYMMDD.json` 是否存在 stale / rejected event。

### Why Was An Alert Suppressed
- 常见原因：
  - `ALERT_DEDUPE_SUPPRESSED`
  - `ALERT_COOLDOWN_ACTIVE`
  - `SOURCE_HEALTH_SUPPRESSED`
  - `NO_ALERT_CANDIDATE`
- 先看：
  - `runtime/reviews/intraday/suppressed_alerts_YYYYMMDD.md`
  - `runtime/reviews/intraday/alert_status_YYYYMMDD.md`

### Why Was A Recommendation Downgraded
- 先看 alert 自身是否已被 suppress。
- 再看 provider health 是否 degraded。
- 再看 state 是否进入 `DEFENSE` 或 `INVALIDATED`。
- 优先看：
  - `session_recommendations_YYYYMMDD.md`
  - `decision_summary_YYYYMMDD.md`
  - `intraday_provider_health_YYYYMMDD.json`

### How Do I Confirm Which Profile And Source Were Actually Used
- 先看 `runtime/manifests/run_registry.json`。
- 再看 `runtime/manifests/checkpoints/*.json` 里的 `logical_run_key`。
- `run_summaries/*.json` 也能看 `profile_name` 和 `source_mode`，但要注意它们可能被同日后续运行覆盖。

### Replay And Real Results Differ: Where Do I Check First
- 第一步看 `intraday_provider_health_YYYYMMDD.json`。
- 第二步看 `event_audit_YYYYMMDD.json`。
- 第三步看 `operator_queue_YYYYMMDD.md` 和 `suppressed_alerts_YYYYMMDD.md`。
- 如果已经做过 manual inputs，再看 `manual_replay_diff_YYYYMMDD.md`。

### Provider Is Degraded / Stale / Conflicting: Which Files Matter
- `runtime/manifests/intraday_provider_health_YYYYMMDD.json`
- `runtime/logs/intraday_provider_health_YYYYMMDD.jsonl`
- `runtime/reviews/intraday/operator_queue_YYYYMMDD.md`
- `runtime/replay/intraday/event_audit_YYYYMMDD.json`

### I Recorded An Operator Action. Why Did It Not Change The Result
- 记录 action 只会写入 action log，不会自动刷新 session artifacts。
- 你还需要运行 `re-evaluate-intraday`。
- 先确认：
  - `operator_actions_YYYYMMDD.jsonl` 里 action 是否存在
  - `operator_action_receipt_*.json` 是否生成

### When Should I Use `re-evaluate-intraday`
- 追加 manual event 后。
- 追加 manual override 后。
- 记录 operator action 后。
- 需要生成 `manual_replay_diff` 解释差异时。

### When Should I Use `re-verify`
- 修改了 verification import 后。
- 日频 pending/manual review 需要重新裁定时。
- 想看 transition 是否从 `still_pending` 变成 `resolved_*` 时。

## Tomorrow: First Real Use In 5 Steps
1. 运行 `run-daily`，并带上 `--verification-session-date`。
2. 查看 `manual_review_queue`，先解决所有 verification gaps。
3. 运行 `build-premarket-seed`，把 watchlist 控制在 `2-5` 个名字。
4. 运行 replay intraday baseline，并检查 `decision_summary`、`session_alerts`、`suppressed_alerts`、`operator_queue`、`provider_health`。
5. 仅在 baseline 正常后，运行 `intraday_real_canary --event-source real`，再拿 replay 做对照解释差异。

## Cheatsheet
## Local GUI Operator Console
- Start command:
  - `python -m auto_stock_pool.gui.app --base-dir . --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --host 127.0.0.1 --port 8000`
- Scope:
  - local paper-only operator console
  - reads current `runtime/` artifacts and `manifests`
  - can trigger the existing jobs without replacing CLI or orchestrator logic
- Pages:
  - `Premarket`
  - `Intraday Overview`
  - `Alerts & Recommendations`
  - `Operator`
  - `Replay`
  - `Runs & Monitor`
- Supported GUI write actions:
  - `run-daily`
  - `run-backtest`
  - `re-verify`
  - `build-premarket-seed`
  - `run-intraday-session`
  - `replay-session`
  - `record-intraday-action`
  - `re-evaluate-intraday`
  - start/stop local intraday monitor loop
- Safety notes:
  - still `paper-only`
  - no real auto trading
  - `intraday_real_canary + real` is shown as canary only
  - GUI operator actions are still auditable through the same runtime artifacts as CLI

- `python -m unittest discover -s tests -p "test_*.py"`: 先确认本地环境和 fixtures 没坏。
- `python run.py run-daily --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20`: 跑日频主流程。
- `python run.py re-verify --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20`: 手工补数后重跑核验。
- `python run.py build-premarket-seed --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20`: 生成盘前 watchlist seed。
- `python run.py run-intraday-session --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --event-source replay`: 跑稳定 replay baseline。
- `python run.py replay-session --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20`: 用 canonical replay log 重放结果。
- `python run.py run-intraday-session --profile intraday_real_canary --trade-date 2026-04-17 --verification-session-date 2026-04-20 --event-source real`: 跑最保守 real-source canary。
- `python run.py record-intraday-action --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20 --operator-id desk-1 --action-type acknowledge_alert --symbol SZSE.002463 --event-time 2026-04-17T09:35:00+08:00 --alert-tier trigger --reason-code OPERATOR_CONFIRMED_BREAKOUT --source-ref operator_note:desk-1`: 记录 operator judgement。
- `python run.py re-evaluate-intraday --profile dev --trade-date 2026-04-17 --verification-session-date 2026-04-20`: 把 manual inputs 和 operator actions 重新合并评估。
