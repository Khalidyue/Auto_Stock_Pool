# Shadow-Run Readiness Audit

## Scope
本文件只基于当前仓库真实存在的代码、配置、测试和 runtime artifacts 做判断，不假设未来功能，不把 canary 路径写成 fully-live。

## Final Verdict
- `ready for controlled shadow run`
- `not ready for scaled real-provider shadow run`

### Why
- 日级主链路、manual review、`re-verify`、盘前 seed、intraday replay/session、operator review、artifact catalog 和 run registry 都已经落地，而且仓库里有真实运行产物。
- 当前 real intraday source 只到 `canary + degraded/fallback` 级别。`intraday_real_canary` 只是 canary profile，真实 provider 仍是 disabled-by-default，real mode 还允许 replay fallback。
- 当前最危险的问题不是“没有流程”，而是“真实 provider 接入后会把 freshness、schema drift、fallback contamination、operator workload、run traceability 的问题放大”。

## Current Ready Capabilities
- 日级边界完整保留为 `performance -> provisional candidate -> secondary verification -> final candidate -> paper preview`，并保持 fail-closed。缺失或冲突的 verification 数据不会 auto-pass。
- `run-daily`、`re-verify`、`build-premarket-seed`、`run-intraday-session`、`replay-session`、`re-evaluate-intraday`、`record-intraday-action` 都已实现，并有 smoke/integration 覆盖。
- intraday state machine、score、suppression、decision output、operator lifecycle 已落地，支持 deterministic replay。
- 日级和盘中都能产出可审计 artifacts，包括 provider health、review queue、operator queue、decision summary、run registry、artifact catalog。
- paper-only execution boundary 明确存在。真实交易执行仍然关闭，仓库里只有 mock/paper executor。

## Readiness Gaps
### P0
- real intraday provider 仍是 disabled-by-default。当前 `intraday_real_canary` 只是 canary，不是 fully-live 主路径。
- real mode 允许 replay fallback。出现 fallback 时，session 还能继续，但这不能算作真实行情源成功。
- 同一天的 intraday run summary 文件名不编码 profile 和 event-source。不同 profile 或 source 的运行可能覆盖同名 summary。

### P1
- freshness 检查仍偏粗。当前实现更接近“日期/时间戳对齐”，还不是适合真实分钟流的 publish lag / latency SLA。
- operator-facing CLI 文本对 degraded / blocked 的解释仍偏弱，很多判断必须靠 artifacts 才能看明白。
- 没有仓库内证据证明 real/canary 路径有与 replay 等价的 backtest discipline。日级 backtest 已落地，但 intraday real/canary 还没有对应证据。

### P2
- real-provider 覆盖主要是 mocked timeout/conflict，不是联网实烟。
- HTTP backend 目前偏 JSON-path 提取，对 dynamic web / HTML / JS-rendered 源不够强壮。

## Replay vs Real/Canary
| Topic | Replay | Real/Canary |
|---|---|---|
| Event source | 本地 fixture 或 canonical replay log | `ProviderChain("intraday_events")` |
| Default health | 通常固定为 healthy | 可能 degraded / unavailable / conflicting |
| Fallback | 不涉及 real source | 可回落到 replay |
| Main use | 最稳定默认路径、回放、排查、operator rehearsal | 小流量真实盯盘 canary |
| Trust level | 高，可 deterministic replay | 低于 replay，必须看 provider health |
| Success definition | 结果一致、artifacts 完整 | 结果可解释，且无 unexplained fallback / conflict / stale 问题 |

## Canary / Degraded / Fallback Only Modules
- `configs/profiles/intraday_real_canary.yaml`
  - 只用于 real intraday canary，不应被当作 fully-live 主路径。
- `configs/providers.yaml` 中的真实 HTTP providers
  - 默认 `enabled: false`，且多个源被标记为 `api_like` 或 `dynamic_web`。
- `allow_replay_fallback_on_error`
  - 这是 canary 安全带，不是生产可信度证明。
- execution adapters
  - 只有 `mock` / `paper`，没有 live broker。

## Top 5 Likely Issues After Enabling Real Provider
1. Schema drift 导致 `map_provider_rows` 或 data path 失效，结果直接变成 empty/unavailable。
2. freshness 口径不足，无法及时识别分钟流延迟、停更或 publish lag。
3. real mode fallback 到 replay 后，shadow-run 会混入 replay 事件，降低真实观测价值。
4. primary/secondary conflict 或 manual review 会快速放大 operator queue 和人工处理负担。
5. Windows 下 run registry / checkpoint 原子写入失败会损伤审计稳定性。

## Dangerous Failure Modes
- source degraded 被 replay fallback 掩盖，团队高估 real source readiness。
- manual review / pending 队列积压，shadow-run 还能跑，但决策闭环已经失真。
- artifacts 已写出，但 run registry / checkpoint 写失败，导致同一轮 run 的 bookkeeping 不完整。
- 同名 summary 被后续运行覆盖，真实 canary 结果难以稳定回溯。
- real provider 结构变化后返回空数据，系统只表现为 degraded，而不是明显 CLI 错误。

## Minimum Shadow-Run Plan
### Defaults
- Recommended profile: `intraday_real_canary`
- Recommended event-source:
  - canary pass: `real`
  - baseline pass: `replay`
- Watchlist size:
  - 默认建议 `2-5` 个名字
  - 优先取 session seed 中最小可行子集
- Trading days:
  - 第 1 阶段先跑 `1` 个交易日
  - 只有在没有 unexplained degraded/fallback contamination 时，再扩到 `3-5` 个连续交易日

### Must-Watch Artifacts
- `runtime/manifests/intraday_provider_health_YYYYMMDD.json`
- `runtime/replay/intraday/event_audit_YYYYMMDD.json`
- `runtime/reviews/intraday/operator_queue_YYYYMMDD.json|md`
- `runtime/reviews/intraday/decision_summary_YYYYMMDD.json|md`
- `runtime/reviews/manual_review_queue_YYYYMMDD.json|md`
- `runtime/manifests/run_registry.json`
- `runtime/manifests/checkpoints/*.json`

### How To Record False Positives / False Negatives
- False positive
  - 用 `record-intraday-action` 记录 operator judgement。
  - 推荐动作是 `suppress_alert` 或 `close_alert`。
  - 在 `--reason-code` 和 `--note` 中明确写 shadow-run 口径，例如 `SHADOW_FALSE_POSITIVE`。
  - 然后执行 `re-evaluate-intraday`，把变化固化到 `manual_replay_diff_YYYYMMDD.json|md`。
- False negative
  - 当前仓库没有专门的 false negative artifact。
  - 用 `runtime/manual/intraday_events_YYYYMMDD.jsonl` 或 `runtime/manual/intraday_overrides_YYYYMMDD.jsonl` 补充事实，再运行 `re-evaluate-intraday`。
  - 变化通过 `manual_input_summary_YYYYMMDD.*` 和 `manual_replay_diff_YYYYMMDD.*` 留痕。
  - 如果需要正式统计口径，`需要人工确认` 是否配套外部台账。

### Stop Or Roll Back To Replay When
- 出现 unexplained replay fallback。
- 同一交易日重复出现 provider conflict / stale / unavailable，且无法在 operator review 中解释。
- run registry / checkpoint 再次出现写入异常。
- unresolved manual-review 或 operator queue 明显累积。
- real/canary 与 replay baseline 的差异无法通过 event audit、provider health、manual inputs 解释。

## P0 Must-Fix List
- 明确把 replay fallback 与 true real-source success 分开统计。
- 在 operator 文档和 command reference 中明确 `intraday_real_canary` 只是 canary。
- 把 intraday same-day run traceability 风险写清楚，优先查看 checkpoint / registry，而不是只看 final summary 文件。

## P1 Improve-Soon List
- 收紧 real intraday freshness / latency 口径。
- 增强 CLI 对 degraded / blocked / fallback 的操作者提示。
- 为 intraday real/canary 建立更严格的 replay-equivalent validation discipline。

## Minimum Shadow-Run Checklist
- 已确认本轮仍是 `paper-only`，没有 live broker。
- 已运行 `run-daily`，并带 `--verification-session-date`。
- 已检查 `manual_review_queue`，确认 unresolved 项目可解释。
- 已运行 `build-premarket-seed`，并把 watchlist 收敛到 `2-5` 个名字。
- 已先运行 replay baseline，并保存 baseline fingerprint。
- 已再运行 real canary，并单独检查 provider health、event audit、operator queue、decision summary。
- 已确认 replay fallback 没被误记为 real source success。
- 已记录所有 false positive / false negative。
- 已定义 stop condition，且值班人知道何时切回 replay。

## Evidence Base
- Boundaries and scope:
  - `AGENTS.md`
  - `README.md`
  - `docs/intraday_system_spec.md`
- Config and source policy:
  - `configs/intraday/session.yaml`
  - `configs/providers.yaml`
  - `configs/profiles/intraday_real_canary.yaml`
  - `configs/execution.yaml`
- Code:
  - `src/auto_stock_pool/app/cli.py`
  - `src/auto_stock_pool/app/jobs.py`
  - `src/auto_stock_pool/intraday/events/source_reader.py`
  - `src/auto_stock_pool/intraday/session/orchestrator.py`
  - `src/auto_stock_pool/providers/factory.py`
  - `src/auto_stock_pool/providers/health.py`
- Tests:
  - `tests/integration/test_intraday_provider_real_mode.py`
  - `tests/integration/test_intraday_session.py`
  - `tests/integration/test_intraday_source_policy.py`
  - `tests/integration/test_intraday_operator_review.py`
  - `tests/integration/test_manual_review_reverify.py`
  - `tests/replay/test_intraday_replay.py`
- Runtime artifacts:
  - `runtime/logs/run_summaries/run-daily_2026-04-17_2026-04-20.json`
  - `runtime/logs/run_summaries/run-intraday-session_2026-04-17.json`
  - `runtime/logs/run_summaries/replay-session_2026-04-17.json`
  - `runtime/reviews/intraday/decision_summary_20260417.json`
  - `runtime/reviews/intraday/operator_queue_20260417.json`
  - `runtime/reviews/manual_review_queue_20260417.json`
  - `runtime/manifests/run_registry.json`

## Need Manual Confirmation
- `run-intraday-session_2026-04-17.json` 会被同日后续运行覆盖。当前仓库里缺一份可直接打开的“最后一次 real canary 详细 summary”，只能从 registry/checkpoint 证明它存在且为 degraded。
- `README.md` 和部分旧 docs 存在编码异常显示，当前判断以代码和其他 artifacts 为准；原始中文文案建议人工确认。
- 当前仓库证据不足以证明做过真正联网的 Eastmoney/HKEX 实烟。
- 当前仓库证据不足以证明 `prod` 有成熟的实际操作流程；它现在只能被视为配置定义的 storage mirror profile。
