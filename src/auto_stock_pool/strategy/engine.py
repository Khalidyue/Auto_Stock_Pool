from __future__ import annotations

from dataclasses import dataclass, field

from auto_stock_pool.config.schema import StrategyConfig
from auto_stock_pool.domain.models import CandidateRecord, DecisionRecord, FundamentalSnapshot, SecurityMaster
from auto_stock_pool.strategy.candidate_builder import build_candidate
from auto_stock_pool.strategy.capital import score_capital
from auto_stock_pool.strategy.performance import passes_performance_filter, score_performance
from auto_stock_pool.strategy.scoring import combine_scores
from auto_stock_pool.strategy.technical import score_technical


@dataclass(slots=True)
class PrimarySelectionResult:
    candidates: list[CandidateRecord] = field(default_factory=list)
    decisions: list[DecisionRecord] = field(default_factory=list)


class PrimaryStrategyEngine:
    def __init__(self, config: StrategyConfig) -> None:
        self.config = config

    def run(
        self,
        run_id: str,
        trade_date: str,
        universe: list[SecurityMaster],
        fundamentals: dict[str, FundamentalSnapshot],
        capitals: dict[str, object],
        technicals: dict[str, object],
    ) -> PrimarySelectionResult:
        result = PrimarySelectionResult()
        allowed_boards = set(self.config.universe.boards)

        for security in universe:
            reason_codes: list[str] = []
            if security.board not in allowed_boards:
                reason_codes.append("UNIVERSE_BOARD_EXCLUDED")
            if self.config.universe.exclude_st and security.is_st:
                reason_codes.append("UNIVERSE_ST_EXCLUDED")
            if self.config.universe.exclude_suspended and security.is_suspended:
                reason_codes.append("UNIVERSE_SUSPENDED_EXCLUDED")
            fundamental = fundamentals.get(security.symbol)
            if fundamental is None:
                reason_codes.append("PERFORMANCE_DATA_MISSING")

            if reason_codes:
                result.decisions.append(
                    DecisionRecord(
                        symbol=security.symbol,
                        trade_date=trade_date,
                        raw_refs=[],
                        factor_values={},
                        threshold_snapshot=self._threshold_snapshot(),
                        score_breakdown={},
                        gate_result="not_started",
                        publish_result="rejected",
                        reason_codes=reason_codes,
                    )
                )
                continue

            assert fundamental is not None
            passed, performance_reasons = passes_performance_filter(fundamental, self.config)
            capital_score, capital_notes = score_capital(capitals.get(security.symbol), self.config)
            technical_score, technical_notes = score_technical(technicals.get(security.symbol), self.config)
            performance_score = score_performance(fundamental)
            total_score = combine_scores(performance_score, capital_score, technical_score, self.config)

            if not passed:
                result.decisions.append(
                    DecisionRecord(
                        symbol=security.symbol,
                        trade_date=trade_date,
                        raw_refs=[fundamental.raw_ref],
                        factor_values={
                            "net_profit_yoy_lower": fundamental.net_profit_yoy_lower,
                            "growth_reason_tags": fundamental.growth_reason_tags,
                        },
                        threshold_snapshot=self._threshold_snapshot(),
                        score_breakdown={
                            "performance": performance_score,
                            "capital": capital_score,
                            "technical": technical_score,
                            "total": total_score,
                        },
                        gate_result="not_started",
                        publish_result="rejected",
                        reason_codes=performance_reasons,
                    )
                )
                continue

            candidate = build_candidate(
                run_id=run_id,
                trade_date=trade_date,
                symbol=security.symbol,
                performance_score=performance_score,
                capital_score=capital_score,
                technical_score=technical_score,
                total_score=total_score,
                rationale=[
                    f"performance_yoy_lower={fundamental.net_profit_yoy_lower:.2f}",
                    *[f"tag={tag}" for tag in fundamental.growth_reason_tags],
                ],
                risk_flags=sorted(set(capital_notes + technical_notes + fundamental.profit_quality_flags)),
                theme_tags=security.industry_tags,
            )
            result.candidates.append(candidate)
            result.decisions.append(
                DecisionRecord(
                    symbol=security.symbol,
                    trade_date=trade_date,
                    raw_refs=[fundamental.raw_ref],
                    factor_values={
                        "net_profit_yoy_lower": fundamental.net_profit_yoy_lower,
                        "growth_reason_tags": fundamental.growth_reason_tags,
                    },
                    threshold_snapshot=self._threshold_snapshot(),
                    score_breakdown=candidate.score_breakdown,
                    gate_result="pending",
                    publish_result="provisional",
                    reason_codes=[],
                )
            )

        result.candidates.sort(key=lambda item: item.score_breakdown["total"], reverse=True)
        for index, candidate in enumerate(result.candidates[: self.config.scoring.top_n_max], start=1):
            candidate.rank = index
        result.candidates = result.candidates[: self.config.scoring.top_n_max]
        return result

    def _threshold_snapshot(self) -> dict[str, object]:
        return {
            "performance": {
                "min_net_profit_yoy_lower": self.config.performance.min_net_profit_yoy_lower,
                "allowed_reason_tags": self.config.performance.allowed_reason_tags,
            },
            "capital": {
                "volume_ratio_min": self.config.capital.volume_ratio_min,
                "volume_ratio_max": self.config.capital.volume_ratio_max,
                "volume_ratio_reject_above": self.config.capital.volume_ratio_reject_above,
                "turnover_pct_min": self.config.capital.turnover_pct_min,
                "turnover_pct_max": self.config.capital.turnover_pct_max,
            },
            "technical": {
                "ma_windows": self.config.technical.ma_windows,
                "breakout_lookback_days": self.config.technical.breakout_lookback_days,
            },
        }
