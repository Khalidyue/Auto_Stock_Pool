# Runtime Log / Artifact Spec And Rerun Strategy

## Failure Recovery And Rerun Strategy
- 运行开始时立即写 `run_registry.json` 和 `checkpoints/<logical_run_key>.json`，状态为 `running`。
- 运行成功后：
  - 更新 registry entry 为 `succeeded` 或 `degraded`。
  - 写 `latest_runs.json` 指向最新成功结果。
  - 写 `run_summaries/*.json` 作为统一调试入口。
- 运行失败时：
  - 写 `runtime/logs/errors/<ticket_id>.log` 保存 traceback。
  - checkpoint 与 registry 都更新为 `failed`。
  - 已经成功落盘的 artifacts 仍保留，用于问题回放。

## Artifact Catalog Schema
- `relative_path`: 相对仓库路径
- `format`: `json` / `jsonl` / `csv` / `markdown`
- `bytes_written`: 文件大小
- `sha256`: 内容哈希
- `row_count`: 表格型 artifact 行数
- `backend_targets`: `filesystem`、可选 `parquet`、可选 `duckdb_catalog`
- `parquet_path`: 若启用 parquet mirror，则记录镜像路径
- `write_mode`: `created` / `updated` / `reused`
- `created_at`: UTC 时间戳
- `job_name`, `logical_run_key`, `run_id`, `profile_name`, `config_hash`
- `metadata`: 扩展上下文，例如 trade date / verification date / backtest window

## Runtime Summary Schema
- `job_name`
- `run_id`
- `profile_name`
- `config_hash`
- `status` 或 `summary`
- `counts`
- `alerts`
- `stages`
- `result_overview`
- `artifacts`

## Validation Commands
```powershell
python -m unittest discover -s tests -p "test_*.py"
python run.py run-daily --trade-date 2026-04-17 --verification-session-date 2026-04-20
python run.py run-backtest --start-date 2026-04-17 --end-date 2026-04-17
```

## Expected New Outputs
- `runtime/manifests/artifact_catalog.json`
- `runtime/manifests/run_registry.json`
- `runtime/manifests/latest_runs.json`
- `runtime/manifests/checkpoints/*.json`
- `runtime/logs/run_summaries/*.json`
- `runtime/logs/errors/*.log` on failure
- optional `runtime/parquet/**/*.parquet`
- optional `runtime/manifests/artifact_catalog.duckdb`
