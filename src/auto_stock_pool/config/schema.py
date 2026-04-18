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
    reviews_dir: str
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
class PremarketSeedConfig:
    include_approved: bool = True
    include_pending: bool = True
    include_manual_review: bool = False
    include_provisional_when_unverified: bool = True
    approved_tier: str = "core"
    pending_tier: str = "observe"
    provisional_tier: str = "observe"
    max_watchlist_size: int = 20


@dataclass(slots=True)
class IntradaySessionConfig:
    event_source_kind: str = "local_file"
    event_source_mode: str = "replay"
    event_path_template: str = "tests/fixtures/intraday/session_events_{trade_date}.jsonl"
    allow_replay_fallback_on_error: bool = True
    suppress_alert_on_source_issue: bool = True
    manual_review_on_source_conflict: bool = True
    reject_out_of_order_events: bool = True
    enforce_session_boundaries: bool = True
    enforce_midday_break: bool = True
    persist_canonical_event_log: bool = True
    start_time: str = "09:30:00"
    end_time: str = "15:00:00"
    midday_break_start: str = "11:30:00"
    midday_break_end: str = "13:00:00"
    stale_after_seconds: int = 120


@dataclass(slots=True)
class IntradayStateMachineConfig:
    watch_score_min: float = 55.0
    armed_score_min: float = 68.0
    trigger_score_min: float = 80.0
    invalidate_score_below: float = 35.0
    defense_pullback_pct: float = 2.5


@dataclass(slots=True)
class IntradayScoringConfig:
    static_weight: float = 0.45
    seed_tier_multipliers: dict[str, float] = field(
        default_factory=lambda: {"core": 1.0, "observe": 0.85, "manual_review": 0.60}
    )
    vwap_hold_weight: float = 10.0
    local_break_confirm_weight: float = 18.0
    vol_surge_weight: float = 10.0
    turnover_ok_weight: float = 8.0
    first_open_reseal_weight: float = 6.0
    second_open_fail_penalty: float = 12.0
    pullback_penalty_max: float = 10.0
    defense_state_penalty: float = 8.0
    invalidated_state_penalty: float = 15.0
    stale_input_penalty: float = 12.0
    vwap_hold_min_pct: float = -0.2
    vwap_hold_full_pct: float = 1.5
    local_break_min_pct: float = 0.3
    local_break_full_pct: float = 1.8
    vol_surge_min: float = 1.8
    vol_surge_full: float = 3.5
    turnover_ok_min: float = 0.8
    turnover_ok_max: float = 2.8
    first_open_window_events: int = 3
    first_open_reseal_dip_pct: float = 0.3
    first_open_reseal_reclaim_pct: float = 0.15
    second_open_fail_window_events: int = 8
    second_open_fail_attempt_pct: float = 1.0
    second_open_fail_below_vwap_pct: float = 0.3
    second_open_fail_pullback_pct: float = 2.2
    pullback_penalty_start_pct: float = 1.5
    pullback_penalty_full_pct: float = 4.0
    clamp_min: float = 0.0
    clamp_max: float = 100.0


@dataclass(slots=True)
class IntradayAlertConfig:
    watch_min_score: float = 55.0
    trigger_min_score: float = 80.0
    defense_min_score: float = 70.0
    cooldown_minutes: int = 5
    cooldown_minutes_by_type: dict[str, int] = field(
        default_factory=lambda: {
            "watch_alert": 5,
            "trigger_alert": 5,
            "defense_alert": 3,
        }
    )
    escalation_min_score_delta: float = 8.0
    evidence_strength_min_delta: float = 6.0
    allow_emit_on_state_upgrade: bool = True
    allow_emit_on_risk_worsen: bool = True
    source_issue_entry_suppression_enabled: bool = True
    source_issue_defense_allow_publish: bool = True
    operator_suppression_blocks_same_type: bool = True
    persist_suppressed_alerts: bool = True


@dataclass(slots=True)
class IntradayRecommendationConfig:
    entry_min_score: float = 55.0
    trigger_min_score: float = 80.0
    defense_min_score: float = 35.0
    low_confidence_score: float = 40.0
    medium_confidence_score: float = 60.0
    high_confidence_score: float = 80.0
    source_issue_confidence_penalty: float = 0.25
    stale_confidence_penalty: float = 0.20
    conflict_confidence_penalty: float = 0.35
    protective_publish_on_source_issue: bool = True
    disclaimer: str = "paper-only / semi-auto suggestion only"


@dataclass(slots=True)
class IntradayReplayConfig:
    persist_event_log: bool = True
    persist_state_log: bool = True
    persist_score_log: bool = True
    persist_alert_log: bool = True
    persist_advice_log: bool = True


@dataclass(slots=True)
class IntradayOperatorConfig:
    actions_path_template: str = "runtime/reviews/intraday/operator_actions_{trade_date}.jsonl"
    manual_event_import_path_template: str = "runtime/manual/intraday_events_{trade_date}.jsonl"
    manual_override_path_template: str = "runtime/manual/intraday_overrides_{trade_date}.jsonl"
    operator_artifact_dir: str = "runtime/reviews/intraday"
    require_reason_codes: bool = True
    require_source_refs: bool = True


@dataclass(slots=True)
class IntradayConfig:
    session: IntradaySessionConfig
    state_machine: IntradayStateMachineConfig
    scoring: IntradayScoringConfig
    alerts: IntradayAlertConfig
    recommendations: IntradayRecommendationConfig
    replay: IntradayReplayConfig
    operator: IntradayOperatorConfig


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
    premarket: PremarketSeedConfig
    intraday: IntradayConfig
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
            "premarket": asdict(self.premarket),
            "intraday": {
                "session": asdict(self.intraday.session),
                "state_machine": asdict(self.intraday.state_machine),
                "scoring": asdict(self.intraday.scoring),
                "alerts": asdict(self.intraday.alerts),
                "recommendations": asdict(self.intraday.recommendations),
                "replay": asdict(self.intraday.replay),
                "operator": asdict(self.intraday.operator),
            },
            "config_hash": self.config_hash,
        }
