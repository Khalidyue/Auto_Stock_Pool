from __future__ import annotations

import json
import unittest
from datetime import datetime

from tests.test_support import ROOT, read_csv_rows


class DataQualityContractTest(unittest.TestCase):
    def test_calendar_rows_are_open_day_ordered(self) -> None:
        rows = read_csv_rows(ROOT / "tests" / "fixtures" / "source" / "calendar.csv")
        parsed = [datetime.strptime(row["trade_date"], "%Y-%m-%d") for row in rows]
        self.assertEqual(parsed, sorted(parsed))
        self.assertTrue(all(str(row["is_open"]).lower() == "true" for row in rows))

    def test_verification_dates_do_not_precede_selection_date(self) -> None:
        rows = read_csv_rows(ROOT / "tests" / "fixtures" / "source" / "verification.csv")
        for row in rows:
            self.assertGreaterEqual(row["verification_session_date"], row["selection_trade_date"])

    def test_capital_flow_rows_have_parseable_numeric_fields(self) -> None:
        rows = read_csv_rows(ROOT / "tests" / "fixtures" / "source" / "capital_flow.csv")
        numeric_fields = ["volume_ratio", "turnover_pct", "net_main_inflow_5d", "price_change_pct"]
        for row in rows:
            for field in numeric_fields:
                self.assertNotEqual(row[field], "")
                float(row[field])

    def test_market_fixture_has_sufficient_history_for_technical_windows(self) -> None:
        rows = read_csv_rows(ROOT / "tests" / "fixtures" / "source" / "market.csv")
        counts: dict[str, int] = {}
        for row in rows:
            if row["trade_date"] <= "2026-04-17":
                counts[row["symbol"]] = counts.get(row["symbol"], 0) + 1
        self.assertTrue(counts)
        self.assertTrue(all(count >= 20 for count in counts.values()))

    def test_announcement_symbols_align_with_fundamentals(self) -> None:
        announcement_payload = json.loads(
            (ROOT / "tests" / "fixtures" / "source" / "announcements.json").read_text(encoding="utf-8")
        )
        fundamentals_payload = json.loads(
            (ROOT / "tests" / "fixtures" / "source" / "fundamentals.json").read_text(encoding="utf-8")
        )
        announcement_symbols = {row["symbol"] for row in announcement_payload}
        fundamentals_symbols = {row["symbol"] for row in fundamentals_payload}
        self.assertTrue(announcement_symbols.issubset(fundamentals_symbols))


if __name__ == "__main__":
    unittest.main()
