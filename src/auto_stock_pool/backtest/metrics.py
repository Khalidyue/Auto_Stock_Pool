from __future__ import annotations


def summarize_backtest(day_results: list[dict]) -> dict:
    if not day_results:
        return {
            "days": 0,
            "approved_candidates": 0,
            "pending_candidates": 0,
            "rejected_candidates": 0,
            "paper_orders": 0,
        }
    return {
        "days": len(day_results),
        "approved_candidates": sum(item["approved_candidates"] for item in day_results),
        "pending_candidates": sum(item["pending_candidates"] for item in day_results),
        "rejected_candidates": sum(item["rejected_candidates"] for item in day_results),
        "paper_orders": sum(item["paper_orders"] for item in day_results),
    }
