# Runtime / Storage Reliability Upgrade

## Scope
- 保持 `run-daily` / `run-backtest` 的既有公共行为和输出路径。
- 不改 `strategy_spec.md`、`src/auto_stock_pool/strategy/engine.py`、`src/auto_stock_pool/gate/verifier.py`、`src/auto_stock_pool/orchestration/pipeline.py` 的策略语义。
- 通过 storage backend、runtime registry、summary/log artifacts 强化可恢复性和可观测性。

## Storage Backend Design
- 默认 backend 仍是 `filesystem`，保留现有 `runtime/raw|normalized|features|candidates|dry_run|backtests|logs|manifests` JSON/CSV/Markdown 工件。
- 新增 `ManagedArtifactStore`：
  - 原子写入，避免部分写坏文件。
  - 对每次 artifact 写入计算 `sha256`、`bytes_written`、`row_count`。
  - 记录 `job_name`、`logical_run_key`、`run_id`、`profile_name`、`config_hash`。
  - 生成统一 artifact catalog：`runtime/manifests/artifact_catalog.json`。
- 可选 backend：
  - `Parquet mirror`：对表格型 JSON/JSONL/CSV 工件镜像到 `runtime/parquet/`。
  - `DuckDB catalog`：把 artifact 元数据写入 `runtime/manifests/artifact_catalog.duckdb`，便于离线检索和审计。
- 默认 `dev` 不启用 Parquet / DuckDB；`prod` profile 默认启用，若依赖缺失则自动退回 filesystem-only，不影响主流程工件。

## Incremental Run And Idempotency Model
- 现有 pipeline 内部 `run_id` 仍保持原样，不做重构。
- 新增 `logical_run_key` 作为稳定幂等键：
  - `run-daily:{profile}:{trade_date}:{verification_session_date}:{config_hash}`
  - `run-backtest:{profile}:{start_date}:{end_date}:{config_hash}`
- 每次执行写入 `runtime/manifests/run_registry.json`，记录尝试状态、完成时间、错误信息、artifact 数量。
- `runtime/manifests/latest_runs.json` 保存每个 `logical_run_key` 最近一次成功/降级成功结果。
- `runtime/manifests/checkpoints/` 记录当前逻辑运行的最近状态，供重跑定位。

## Observability Outputs
- `runtime/logs/run_summaries/*.json`：汇总每次 daily/backtest 的 counts、alerts、stages、artifact 列表。
- `runtime/logs/errors/*.log`：异常堆栈。
- `runtime/manifests/artifact_catalog.json`：每个 artifact 的路径、格式、哈希、大小、backend targets。
- 保留现有 `strategy_audit_YYYYMMDD.jsonl` 与 `run_manifest_YYYYMMDD.json`，不替代。

## Non-Goals In This Round
- 不引入新的真实数据 provider。
- 不把 pipeline 改成分布式调度。
- 不改变 candidate 状态机和次日二次核验逻辑。
