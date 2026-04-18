"""Premarket selection service."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pratical_tools.configuration import AppConfig, DataMode
from pratical_tools.io_utils import envelope_to_payload, now_iso, write_json, write_markdown
from pratical_tools.market_data import MarketDataGateway
from pratical_tools.models.filters import validate_candidate_inputs
from pratical_tools.models.scoring import (
    combine_weighted_scores,
    score_capital_block,
    score_performance_block,
    score_technical_block,
)
from pratical_tools.types import ArtifactEnvelope, PremarketCandidate


@dataclass(slots=True)
class PremarketRejection:
    symbol: str
    name: str
    sector: str
    sector_type: str
    reject_reasons: list[str] = field(default_factory=list)
    selected_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "name": self.name,
            "sector": self.sector,
            "sector_type": self.sector_type,
            "reject_reasons": list(self.reject_reasons),
            "selected_reasons": list(self.selected_reasons),
        }


@dataclass(slots=True)
class PremarketRunResult:
    trade_date: str
    data_mode: str
    candidates: list[PremarketCandidate]
    rejections: list[PremarketRejection]
    artifact_paths: dict[str, str]


class PremarketService:
    """Read normalized data, rank candidates, and emit artifacts."""

    def __init__(
        self,
        config: AppConfig,
        data_mode: DataMode,
        gateway: MarketDataGateway | None = None,
    ) -> None:
        self.config = config
        self.data_mode = data_mode
        self.gateway = gateway or MarketDataGateway(config, data_mode)

    def run(
        self,
        trade_date: str,
        *,
        group_by: str = "industry",
        sector_names: list[str] | None = None,
        symbol_limit: int | None = None,
        artifact_namespace: str = "premarket",
    ) -> PremarketRunResult:
        """Run the lightweight premarket pipeline."""

        securities = self.gateway.load_security_master()
        if symbol_limit is not None:
            securities = securities[:symbol_limit]
        symbols = [security.symbol for security in securities]
        sectors = self.gateway.load_sector_membership(symbols)
        sector_map = _sector_map(sectors)
        daily_bars = self.gateway.load_daily_bars(symbols, trade_date, lookback_days=int(self.config.premarket.get("lookback_days", 40)))
        financials = {item.symbol: item for item in self.gateway.load_financial_snapshots(symbols, trade_date)}
        capitals = {item.symbol: item for item in self.gateway.load_capital_snapshots(symbols, trade_date)}
        bars_by_symbol = _bars_by_symbol(daily_bars)

        candidates: list[PremarketCandidate] = []
        rejections: list[PremarketRejection] = []
        selected_sector_names = set(sector_names or [])
        allowed_boards = list(self.config.premarket.get("allowed_boards", []))

        for security in securities:
            sector_type, sector_name = _pick_sector(
                sector_map.get(security.symbol, []),
                preferred_type=group_by,
                allowed_names=selected_sector_names if selected_sector_names else None,
            )
            if selected_sector_names and sector_name not in selected_sector_names:
                continue
            financial = financials.get(security.symbol)
            capital = capitals.get(security.symbol)
            validation_reasons = validate_candidate_inputs(security, financial, capital, allowed_boards)
            if validation_reasons:
                rejections.append(
                    PremarketRejection(
                        symbol=security.symbol,
                        name=security.name,
                        sector=sector_name,
                        sector_type=sector_type,
                        reject_reasons=validation_reasons,
                    )
                )
                continue

            performance_score, performance_selected, performance_rejected = score_performance_block(
                financial,
                dict(self.config.premarket.get("performance", {})),
            )
            technical_score, technical_selected, technical_rejected = score_technical_block(
                bars_by_symbol.get(security.symbol, []),
                dict(self.config.premarket.get("technical", {})),
            )
            capital_score, capital_selected, capital_rejected = score_capital_block(
                capital,
                dict(self.config.premarket.get("capital", {})),
            )
            total_score = combine_weighted_scores(
                performance_score,
                technical_score,
                capital_score,
                dict(self.config.premarket.get("weights", {})),
            )

            reject_reasons = performance_rejected + technical_rejected + capital_rejected
            selected_reasons = performance_selected + technical_selected + capital_selected
            if reject_reasons:
                rejections.append(
                    PremarketRejection(
                        symbol=security.symbol,
                        name=security.name,
                        sector=sector_name,
                        sector_type=sector_type,
                        reject_reasons=reject_reasons,
                        selected_reasons=selected_reasons,
                    )
                )
                continue

            candidates.append(
                PremarketCandidate(
                    symbol=security.symbol,
                    name=security.name,
                    sector=sector_name,
                    sector_type=sector_type,
                    performance_score=performance_score,
                    technical_score=technical_score,
                    capital_score=capital_score,
                    total_score=total_score,
                    rank=None,
                    passed_filters=["BASE_VALIDATION", "PERFORMANCE", "TECHNICAL", "CAPITAL"],
                    reject_reasons=[],
                    selected_reasons=selected_reasons,
                )
            )

        candidates = _rank_candidates(candidates, group_by)
        artifact_paths = self._write_artifacts(
            trade_date=trade_date,
            candidates=candidates,
            rejections=rejections,
            artifact_namespace=artifact_namespace,
        )
        return PremarketRunResult(
            trade_date=trade_date,
            data_mode=self.data_mode.value,
            candidates=candidates,
            rejections=rejections,
            artifact_paths=artifact_paths,
        )

    def _write_artifacts(
        self,
        *,
        trade_date: str,
        candidates: list[PremarketCandidate],
        rejections: list[PremarketRejection],
        artifact_namespace: str,
    ) -> dict[str, str]:
        artifact_dir = self.config.resolve(self.config.paths["artifacts_dir"]) / artifact_namespace
        slug = trade_date.replace("-", "")
        mode = self.data_mode.value

        candidates_path = artifact_dir / f"premarket_candidates_{slug}_{mode}.json"
        markdown_path = artifact_dir / f"premarket_candidates_{slug}_{mode}.md"
        rejections_path = artifact_dir / f"premarket_rejections_{slug}_{mode}.json"
        summary_path = artifact_dir / f"premarket_summary_{slug}_{mode}.json"

        candidate_envelope = ArtifactEnvelope(
            config_hash=self.config.config_hash,
            config_version=self.config.config_version,
            generated_at=now_iso(),
            data_mode=self.data_mode.value,
            payload=[candidate.to_dict() for candidate in candidates],
        )
        rejection_envelope = ArtifactEnvelope(
            config_hash=self.config.config_hash,
            config_version=self.config.config_version,
            generated_at=now_iso(),
            data_mode=self.data_mode.value,
            payload=[rejection.to_dict() for rejection in rejections],
        )
        summary_envelope = ArtifactEnvelope(
            config_hash=self.config.config_hash,
            config_version=self.config.config_version,
            generated_at=now_iso(),
            data_mode=self.data_mode.value,
            payload={
                "trade_date": trade_date,
                "candidate_count": len(candidates),
                "rejection_count": len(rejections),
                "top_symbols": [candidate.symbol for candidate in candidates[:5]],
            },
        )
        write_json(candidates_path, envelope_to_payload(candidate_envelope))
        write_markdown(markdown_path, _render_markdown(trade_date, self.config.config_hash, candidates))
        write_json(rejections_path, envelope_to_payload(rejection_envelope))
        write_json(summary_path, envelope_to_payload(summary_envelope))
        return {
            "candidates_json": str(candidates_path.resolve()),
            "candidates_markdown": str(markdown_path.resolve()),
            "rejections_json": str(rejections_path.resolve()),
            "summary_json": str(summary_path.resolve()),
        }


def _bars_by_symbol(bars: list[object]) -> dict[str, list[object]]:
    grouped: dict[str, list[object]] = defaultdict(list)
    for bar in bars:
        grouped[bar.symbol].append(bar)
    for symbol_bars in grouped.values():
        symbol_bars.sort(key=lambda item: item.date)
    return grouped


def _sector_map(memberships: list[object]) -> dict[str, list[object]]:
    grouped: dict[str, list[object]] = defaultdict(list)
    for item in memberships:
        grouped[item.symbol].append(item)
    return grouped


def _pick_sector(
    memberships: list[object],
    *,
    preferred_type: str,
    allowed_names: set[str] | None,
) -> tuple[str, str]:
    if not memberships:
        return "unknown", "unclassified"
    ordered = sorted(
        memberships,
        key=lambda item: (0 if item.sector_type == preferred_type else 1, item.sector_type, item.sector_name),
    )
    for item in ordered:
        if allowed_names and item.sector_name not in allowed_names:
            continue
        return item.sector_type, item.sector_name
    fallback = ordered[0]
    return fallback.sector_type, fallback.sector_name


def _rank_candidates(candidates: list[PremarketCandidate], group_by: str) -> list[PremarketCandidate]:
    grouped: dict[str, list[PremarketCandidate]] = defaultdict(list)
    for candidate in candidates:
        key = candidate.sector if group_by else "all"
        grouped[key].append(candidate)
    ordered: list[PremarketCandidate] = []
    for sector_name in sorted(grouped):
        sector_rows = sorted(grouped[sector_name], key=lambda item: item.total_score, reverse=True)
        ordered.extend(sector_rows)
    for index, candidate in enumerate(ordered, start=1):
        candidate.rank = index
    return ordered


def _render_markdown(trade_date: str, config_hash: str, candidates: list[PremarketCandidate]) -> str:
    lines = [
        "# Premarket Candidates",
        "",
        f"- Trade Date: {trade_date}",
        f"- Config Hash: `{config_hash}`",
        "",
        "| Rank | Symbol | Sector | Performance | Technical | Capital | Total | Selected Reasons |",
        "|---|---|---|---:|---:|---:|---:|---|",
    ]
    for candidate in candidates:
        lines.append(
            f"| {candidate.rank or '-'} | {candidate.symbol} | {candidate.sector} | "
            f"{candidate.performance_score:.2f} | {candidate.technical_score:.2f} | "
            f"{candidate.capital_score:.2f} | {candidate.total_score:.2f} | "
            f"{'; '.join(candidate.selected_reasons) or '-'} |"
        )
    if not candidates:
        lines.append("| - | - | - | 0.00 | 0.00 | 0.00 | 0.00 | - |")
    lines.append("")
    return "\n".join(lines)
