from __future__ import annotations


def next_trade_date(calendar_rows: list[dict], current_date: str) -> str | None:
    open_days = sorted(row["trade_date"] for row in calendar_rows if str(row.get("is_open", "true")).lower() in {"1", "true", "yes"})
    for index, trade_date in enumerate(open_days):
        if trade_date == current_date and index + 1 < len(open_days):
            return open_days[index + 1]
    return None
