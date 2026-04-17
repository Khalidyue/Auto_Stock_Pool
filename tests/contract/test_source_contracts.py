from __future__ import annotations

import csv
import json
import unittest
from collections import defaultdict
from datetime import datetime

from tests.test_support import ROOT, read_csv_rows


class SourceContractTest(unittest.TestCase):
    def test_universe_contract_has_required_columns(self) -> None:
        path = ROOT / "tests" / "fixtures" / "source" / "universe.csv"
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            required = {"symbol", "exchange", "board", "is_st", "is_suspended", "industry_tags"}
            self.assertTrue(required.issubset(set(reader.fieldnames or [])))
            rows = list(reader)
        self.assertGreaterEqual(len(rows), 1)
        self.assertEqual(len({row["symbol"] for row in rows}), len(rows))

    def test_fundamental_contract_has_required_fields(self) -> None:
        path = ROOT / "tests" / "fixtures" / "source" / "fundamentals.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        required = {"symbol", "report_period", "as_of_date", "net_profit_yoy_lower", "growth_reason_tags"}
        self.assertTrue(required.issubset(set(payload[0].keys())))
        self.assertEqual(len({(row["symbol"], row["report_period"]) for row in payload}), len(payload))

    def test_market_contract_has_required_columns_and_monotonic_dates(self) -> None:
        path = ROOT / "tests" / "fixtures" / "source" / "market.csv"
        rows = read_csv_rows(path)
        required = {
            "symbol",
            "trade_date",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "amount",
            "adj_type",
            "source",
        }
        self.assertTrue(required.issubset(rows[0].keys()))

        grouped: dict[str, list[str]] = defaultdict(list)
        for row in rows:
            grouped[row["symbol"]].append(row["trade_date"])
        for dates in grouped.values():
            parsed = [datetime.strptime(item, "%Y-%m-%d") for item in dates]
            self.assertEqual(parsed, sorted(parsed))

    def test_verification_contract_has_required_columns(self) -> None:
        path = ROOT / "tests" / "fixtures" / "source" / "verification.csv"
        rows = read_csv_rows(path)
        required = {
            "symbol",
            "selection_trade_date",
            "verification_session_date",
            "verification_source_group",
            "status",
            "price_up_with_volume",
            "volume_ratio_value",
            "turnover_rate_value",
            "close_value",
            "ma_5",
            "ma_10",
            "ma_20",
            "ma_bullish_alignment",
            "breakout_platform_flag",
            "breakout_confirmed_by_volume",
            "consecutive_large_gain_days",
        }
        self.assertTrue(required.issubset(rows[0].keys()))


if __name__ == "__main__":
    unittest.main()
