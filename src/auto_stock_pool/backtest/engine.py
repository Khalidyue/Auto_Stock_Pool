from __future__ import annotations

from dataclasses import dataclass, field

from auto_stock_pool.backtest.metrics import summarize_backtest
from auto_stock_pool.backtest.replay import next_trade_date


@dataclass(slots=True)
class BacktestReport:
    start_date: str
    end_date: str
    days: list[dict] = field(default_factory=list)
    summary: dict = field(default_factory=dict)


class ReplayBacktestEngine:
    def __init__(self, pipeline: object, calendar_rows: list[dict]) -> None:
        self.pipeline = pipeline
        self.calendar_rows = calendar_rows

    def run(self, start_date: str, end_date: str) -> BacktestReport:
        report = BacktestReport(start_date=start_date, end_date=end_date)
        open_days = [
            row["trade_date"]
            for row in self.calendar_rows
            if start_date <= row["trade_date"] <= end_date
            and str(row.get("is_open", "true")).lower() in {"1", "true", "yes"}
        ]
        for trade_date in open_days:
            verification_date = next_trade_date(self.calendar_rows, trade_date)
            result = self.pipeline.run(
                trade_date=trade_date,
                verification_session_date=verification_date,
                persist_outputs=False,
            )
            report.days.append(
                {
                    "trade_date": trade_date,
                    "verification_session_date": verification_date,
                    "approved_candidates": len(result.approved_candidates),
                    "pending_candidates": len(result.pending_candidates),
                    "rejected_candidates": len(result.rejected_decisions),
                    "paper_orders": len(result.order_intents),
                }
            )
        report.summary = summarize_backtest(report.days)
        return report
