# Data Fields

Primary dataclasses:

- `SecurityRecord`
- `DailyBar`
- `CapitalSnapshot`
- `FinancialSnapshot`
- `SectorMembership`
- `PremarketCandidate`
- `IntradayBar`
- `BoardStateAssessment`
- `IntradaySnapshot`
- `AlertEvent`
- `ArtifactEnvelope`

Field conventions:

- internal symbols use `000001.SZ` / `600519.SH`
- percentages are normalized to percentage points, for example `5.2` means `5.2%`
- all JSON artifacts include `config_hash`, `config_version`, `generated_at`, and `data_mode`
- board-state signals are marked approximate and must not be treated as hard truth
