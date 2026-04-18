from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

from .schema import (
    AlertsConfig,
    AppConfig,
    BacktestConfig,
    CapitalConfig,
    ExecutionConfig,
    IntradayAlertConfig,
    IntradayConfig,
    IntradayOperatorConfig,
    IntradayReplayConfig,
    IntradayRecommendationConfig,
    IntradayScoringConfig,
    IntradaySessionConfig,
    IntradayStateMachineConfig,
    LoggingConfig,
    PathsConfig,
    PerformanceConfig,
    PremarketSeedConfig,
    RetryConfig,
    RuntimeConfig,
    RuntimeObservabilityConfig,
    RuntimeRerunConfig,
    RuntimeStorageConfig,
    SchedulerConfig,
    ScoringConfig,
    SourceChain,
    SourceEntry,
    StrategyConfig,
    SystemConfig,
    TechnicalConfig,
    UniverseConfig,
)
from ..domain.enums import ExecutionMode


REQUIRED_STRATEGY_KEYS = [
    "performance.min_net_profit_yoy_lower",
    "performance.allowed_reason_tags",
    "capital.volume_ratio_min",
    "capital.volume_ratio_max",
    "capital.volume_ratio_reject_above",
    "capital.turnover_pct_min",
    "capital.turnover_pct_max",
    "technical.ma_windows",
    "technical.require_bull_stack",
    "technical.breakout_lookback_days",
    "technical.reject_patterns",
    "scoring.weights.performance",
    "scoring.weights.capital",
    "scoring.weights.technical",
]


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _get_nested(data: dict[str, Any], dotted_key: str) -> Any:
    current: Any = data
    for part in dotted_key.split("."):
        if not isinstance(current, dict) or part not in current:
            raise ValueError(f"Missing required config key: {dotted_key}")
        current = current[part]
    return current


def _source_chain(payload: dict[str, Any]) -> SourceChain:
    return SourceChain(
        primary=SourceEntry(**payload.get("primary", {})),
        secondary=SourceEntry(**payload.get("secondary", {})),
        manual_import=SourceEntry(**payload.get("manual_import", {})),
    )


def _build_config(base_dir: Path, profile: str, data: dict[str, Any]) -> AppConfig:
    strategy_data = data["strategy"]
    for key in REQUIRED_STRATEGY_KEYS:
        _get_nested(strategy_data, key)

    system = SystemConfig(
        logging=LoggingConfig(**data["logging"]),
        paths=PathsConfig(**data["paths"]),
        retry=RetryConfig(**data["retry"]),
        alerts=AlertsConfig(**data["alerts"]),
        scheduler=SchedulerConfig(**data["scheduler"]),
    )
    runtime = RuntimeConfig(
        storage=RuntimeStorageConfig(**data["runtime"]["storage"]),
        rerun=RuntimeRerunConfig(**data["runtime"]["rerun"]),
        observability=RuntimeObservabilityConfig(**data["runtime"]["observability"]),
    )
    strategy = StrategyConfig(
        strategy_id=strategy_data["strategy_id"],
        universe=UniverseConfig(**strategy_data["universe"]),
        performance=PerformanceConfig(**strategy_data["performance"]),
        capital=CapitalConfig(**strategy_data["capital"]),
        technical=TechnicalConfig(**strategy_data["technical"]),
        scoring=ScoringConfig(**strategy_data["scoring"]),
    )
    execution = ExecutionConfig(**data["execution"])
    if execution.mode != ExecutionMode.PAPER.value:
        raise ValueError("Only paper execution mode is allowed in V1.")
    if execution.enable_live_trading:
        raise ValueError("Live trading must remain disabled in V1.")
    if set(strategy.scoring.weights) != {"performance", "capital", "technical"}:
        raise ValueError("Scoring weights must include performance, capital, and technical.")

    config_payload = {
        "profile_name": profile,
        "logging": data["logging"],
        "paths": data["paths"],
        "retry": data["retry"],
        "alerts": data["alerts"],
        "scheduler": data["scheduler"],
        "runtime": data["runtime"],
        "sources": data["sources"],
        "strategy": strategy_data,
        "backtest": data["backtest"],
        "execution": data["execution"],
        "premarket": data["premarket"],
        "intraday": data["intraday"],
    }
    config_hash = hashlib.sha256(
        json.dumps(config_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]

    return AppConfig(
        base_dir=base_dir,
        profile_name=profile,
        system=system,
        runtime=runtime,
        sources={name: _source_chain(chain) for name, chain in data["sources"].items()},
        strategy=strategy,
        backtest=BacktestConfig(**data["backtest"]),
        execution=execution,
        premarket=PremarketSeedConfig(**data["premarket"]),
        intraday=IntradayConfig(
            session=IntradaySessionConfig(**data["intraday"]["session"]),
            state_machine=IntradayStateMachineConfig(**data["intraday"]["state_machine"]),
            scoring=IntradayScoringConfig(**data["intraday"]["scoring"]),
            alerts=IntradayAlertConfig(**data["intraday"]["alerts"]),
            recommendations=IntradayRecommendationConfig(**data["intraday"].get("recommendations", {})),
            replay=IntradayReplayConfig(**data["intraday"]["replay"]),
            operator=IntradayOperatorConfig(**data["intraday"].get("operator", {})),
        ),
        config_hash=config_hash,
    )


def load_app_config(base_dir: str | Path, profile: str = "dev") -> AppConfig:
    root = Path(base_dir).resolve()
    merged = {
        **_load_yaml(root / "configs" / "system.yaml"),
        "runtime": _load_yaml(root / "configs" / "runtime.yaml"),
        "sources": _load_yaml(root / "configs" / "sources.yaml"),
        "strategy": _load_yaml(root / "configs" / "strategy" / "performance_capital_technical.yaml"),
        "backtest": _load_yaml(root / "configs" / "backtest.yaml"),
        "execution": _load_yaml(root / "configs" / "execution.yaml"),
        "premarket": _load_yaml(root / "configs" / "premarket" / "seed.yaml"),
        "intraday": _load_yaml(root / "configs" / "intraday" / "session.yaml"),
    }
    profile_path = root / "configs" / "profiles" / f"{profile}.yaml"
    if profile_path.exists():
        merged = _deep_merge(merged, _load_yaml(profile_path))
    return _build_config(root, profile, merged)
