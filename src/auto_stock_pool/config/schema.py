from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class LoggingConfig:
    level: str = "INFO"
    audit_jsonl: bool = True


@dataclass(slots=True)
class PathsConfig:
    runtime_dir: str
    raw_dir: str
    normalized_dir: str
    features_dir: str
    replay_dir: str
    candidates_dir: str
    backtests_dir: str
    dry_run_dir: str
    logs_dir: str
    manifests_dir: str


@dataclass(slots=True)
class RetryConfig:
    max_attempts: int = 3
    backoff_seconds: int = 2


@dataclass(slots=True)
class AlertsConfig:
    min_candidates_warn: int = 1
    max_pending_ratio_warn: float = 0.75
    stale_hours_warn: int = 24
    candidate_publish_delay_minutes: int = 15


@dataclass(slots=True)
class SchedulerConfig:
    pre_open_verification_cutoff: str = "09:25"
    stages: list[str] = field(default_factory=list)


@dataclass(slots=True)
class RuntimeStorageConfig:
    backend: str = "filesystem"
    atomic_writes: bool = True
    enable_parquet_mirror: bool = False
    enable_duckdb_catalog: bool = False
    parquet_dir: str = "runtime/parquet"
    duckdb_path: str = "runtime/manifests/artifact_catalog.duckdb"
    artifact_manifest_path: str = "runtime/manifests/artifact_catalog.json"


@dataclass(slots=True)
class RuntimeRerunConfig:
    run_registry_path: str = "runtime/manifests/run_registry.json"
    latest_runs_path: str = "runtime/manifests/latest_runs.json"
    checkpoint_dir: str = "runtime/manifests/checkpoints"
    summary_dir: str = "runtime/logs/run_summaries"
    error_trace_dir: str = "runtime/logs/errors"
    keep_latest_success_pointer: bool = True


@dataclass(slots=True)
class RuntimeObservabilityConfig:
    emit_stage_summary: bool = True
    emit_result_summary: bool = True
    include_artifact_hashes: bool = True


@dataclass(slots=True)
class RuntimeConfig:
    storage: RuntimeStorageConfig
    rerun: RuntimeRerunConfig
    observability: RuntimeObservabilityConfig


@dataclass(slots=True)
class SystemConfig:
    logging: LoggingConfig
    paths: PathsConfig
    retry: RetryConfig
    alerts: AlertsConfig
    scheduler: SchedulerConfig


@dataclass(slots=True)
class SourceEntry:
    kind: str = "disabled"
    path: str = ""


@dataclass(slots=True)
class SourceChain:
    primary: SourceEntry
    secondary: SourceEntry
    manual_import: SourceEntry


@dataclass(slots=True)
class UniverseConfig:
    boards: list[str]
    exclude_st: bool
    exclude_suspended: bool


@dataclass(slots=True)
class PerformanceConfig:
    min_net_profit_yoy_lower: float
    allowed_reason_tags: list[str]
    reject_profit_quality_flags: list[str]
    preferred_themes: list[str]


@dataclass(slots=True)
class CapitalConfig:
    secondary_gate_required: bool
    volume_ratio_min: float
    volume_ratio_max: float
    volume_ratio_reject_above: float
    turnover_pct_min: float
    turnover_pct_max: float
    require_positive_price_move: bool
    score_bonus: dict[str, float]


@dataclass(slots=True)
class TechnicalConfig:
    secondary_gate_required: bool
    ma_windows: list[int]
    require_close_above_ma5: bool
    require_bull_stack: bool
    breakout_lookback_days: int
    require_breakout_volume_confirmation: bool
    reject_patterns: list[str]
    max_consecutive_large_gain_days: int
    large_gain_threshold: float


@dataclass(slots=True)
class ScoringConfig:
    weights: dict[str, float]
    top_n_min: int
    top_n_max: int


@dataclass(slots=True)
class StrategyConfig:
    strategy_id: str
    universe: UniverseConfig
    performance: PerformanceConfig
    capital: CapitalConfig
    technical: TechnicalConfig
    scoring: ScoringConfig


@dataclass(slots=True)
class BacktestConfig:
    execution_model: str
    default_holding_days: int
    fee_bps: int
    slippage_bps: int
    allow_limit_up_fill: bool
    allow_limit_down_exit: bool


@dataclass(slots=True)
class ExecutionConfig:
    mode: str
    enable_live_trading: bool
    broker_adapter: str
    default_price_reference: str
    default_sizing_rule_id: str
    max_open_positions: int


@dataclass(slots=True)
class AppConfig:
    base_dir: Path
    profile_name: str
    system: SystemConfig
    runtime: RuntimeConfig
    sources: dict[str, SourceChain]
    strategy: StrategyConfig
    backtest: BacktestConfig
    execution: ExecutionConfig
    config_hash: str

    def path(self, value: str) -> Path:
        return self.base_dir / value

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile_name": self.profile_name,
            "system": {
                "logging": asdict(self.system.logging),
                "paths": asdict(self.system.paths),
                "retry": asdict(self.system.retry),
                "alerts": asdict(self.system.alerts),
                "scheduler": asdict(self.system.scheduler),
            },
            "runtime": {
                "storage": asdict(self.runtime.storage),
                "rerun": asdict(self.runtime.rerun),
                "observability": asdict(self.runtime.observability),
            },
            "sources": {
                name: {
                    "primary": asdict(chain.primary),
                    "secondary": asdict(chain.secondary),
                    "manual_import": asdict(chain.manual_import),
                }
                for name, chain in self.sources.items()
            },
            "strategy": {
                "strategy_id": self.strategy.strategy_id,
                "universe": asdict(self.strategy.universe),
                "performance": asdict(self.strategy.performance),
                "capital": asdict(self.strategy.capital),
                "technical": asdict(self.strategy.technical),
                "scoring": asdict(self.strategy.scoring),
            },
            "backtest": asdict(self.backtest),
            "execution": asdict(self.execution),
            "config_hash": self.config_hash,
        }
