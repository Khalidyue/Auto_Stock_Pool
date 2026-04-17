from __future__ import annotations

from collections import defaultdict

from auto_stock_pool.config.schema import StrategyConfig
from auto_stock_pool.domain.models import CapitalSnapshot, MarketSnapshot, TechnicalSnapshot


def merge_capital_and_northbound(
    capitals: list[CapitalSnapshot], northbound_rows: list[dict], trade_date: str
) -> dict[str, CapitalSnapshot]:
    capital_map = {
        capital.symbol: capital
        for capital in capitals
        if capital.trade_date == trade_date
    }
    for row in northbound_rows:
        if row["trade_date"] != trade_date or row["symbol"] not in capital_map:
            continue
        capital_map[row["symbol"]].northbound_net_buy_5d = float(row.get("northbound_net_buy_5d", 0.0))
    return capital_map


def build_technical_snapshots(
    bars: list[MarketSnapshot], trade_date: str, config: StrategyConfig
) -> dict[str, TechnicalSnapshot]:
    by_symbol: dict[str, list[MarketSnapshot]] = defaultdict(list)
    for bar in bars:
        by_symbol[bar.symbol].append(bar)

    results: dict[str, TechnicalSnapshot] = {}
    lookback = config.technical.breakout_lookback_days
    large_gain_threshold = config.technical.large_gain_threshold

    for symbol, symbol_bars in by_symbol.items():
        symbol_bars.sort(key=lambda item: item.trade_date)
        closes = [bar.close for bar in symbol_bars]
        volumes = [bar.volume for bar in symbol_bars]
        dates = [bar.trade_date for bar in symbol_bars]
        if trade_date not in dates:
            continue
        index = dates.index(trade_date)
        if index < max(config.technical.ma_windows) - 1:
            continue

        def moving_average(window: int) -> float:
            values = closes[index - window + 1 : index + 1]
            return sum(values) / window

        ma_5 = moving_average(5)
        ma_10 = moving_average(10)
        ma_20 = moving_average(20)
        close = closes[index]
        recent_window = closes[max(0, index - lookback) : index]
        volume_window = volumes[max(0, index - 5) : index] or [volumes[index]]
        breakout = bool(recent_window) and close > max(recent_window)
        breakout_with_volume = breakout and volumes[index] > (sum(volume_window) / len(volume_window))

        consecutive_large_gain_days = 0
        cursor = index
        while cursor > 0:
            pct = (closes[cursor] - closes[cursor - 1]) / closes[cursor - 1]
            if pct >= large_gain_threshold:
                consecutive_large_gain_days += 1
                cursor -= 1
                continue
            break

        technical = TechnicalSnapshot(
            symbol=symbol,
            trade_date=trade_date,
            ma_5=round(ma_5, 4),
            ma_10=round(ma_10, 4),
            ma_20=round(ma_20, 4),
            close_above_ma5=close > ma_5,
            bull_stack=ma_5 > ma_10 > ma_20,
            platform_breakout=breakout,
            breakout_with_volume=breakout_with_volume,
            recent_overextension_flag=consecutive_large_gain_days > config.technical.max_consecutive_large_gain_days,
            consecutive_large_gain_days=consecutive_large_gain_days,
            source="derived_market_bars",
            source_group="derived_market_bars",
            is_verified=False,
        )
        results[symbol] = technical

    return results
