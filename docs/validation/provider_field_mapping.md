# Provider Field Mapping

## Announcements

### Canonical Output
- `announcement_id`
- `symbol`
- `announcement_type`
- `publish_ts`
- `report_period`
- `headline`
- `source`
- `raw_ref`
- `effective_trade_date`

### Supported Schemas
- `canonical_announcements_v1`
  - Pass-through for fixture/manual import files
  - Requires canonical names already present
- `eastmoney_announcements_v1`
  - `SECURITY_CODE` -> `symbol`
  - `NOTICE_DATE` / `publishTime` -> `publish_ts`
  - `REPORT_DATE` -> `report_period`
  - `TITLE` -> `headline`
  - `ART_CODE` -> `announcement_id` / `raw_ref`

### Timestamp Rule
- Canonical form is local exchange wall-clock `YYYY-MM-DDTHH:MM:SS`
- `effective_trade_date` defaults to `publish_ts[:10]` if source does not provide it

## Market Bars

### Canonical Output
- `symbol`
- `trade_date`
- `open`
- `high`
- `low`
- `close`
- `volume`
- `amount`
- `adj_type`
- `source`

### Supported Schemas
- `canonical_market_bars_v1`
  - Pass-through fixture/manual import
- `eastmoney_market_bars_v1`
- `akshare_market_bars_v1`
  - `code` -> `symbol`
  - `date` -> `trade_date`
  - `open/high/low/close/volume/amount` -> same-name canonical fields

### Data Quality Checks
- required OHLCV fields must exist
- `low <= high`
- `trade_date` must normalize to `YYYY-MM-DD`

## Capital Flow

### Canonical Output
- `symbol`
- `trade_date`
- `volume_ratio`
- `turnover_pct`
- `net_main_inflow_5d`
- `northbound_net_buy_5d`
- `price_change_pct`
- `source`
- `source_group`
- `is_verified`

### Supported Schemas
- `canonical_capital_flow_v1`
- `eastmoney_capital_flow_v1`
  - `SECURITY_CODE` / `code` -> `symbol`
  - `TRADE_DATE` / `date` -> `trade_date`
  - `VOLUME_RATIO` / `volumeRatio` -> `volume_ratio`
  - `TURNOVER_RATE` / `turnoverRate` -> `turnover_pct`
  - `MAIN_NET_INFLOW_5D` / `mainNetInflow5d` -> `net_main_inflow_5d`
  - `CHANGE_PERCENT` / `changePercent` -> `price_change_pct`

### Data Quality Checks
- `trade_date` required
- negative `volume_ratio` rejected
- source fields never pass through to strategy layer

## Northbound

### Canonical Output
- `symbol`
- `trade_date`
- `northbound_net_buy_5d`
- `northbound_holding_change_5d`
- `source`
- `source_group`

### Supported Schemas
- `canonical_northbound_v1`
- `hkex_northbound_v1`
  - `stockCode` / `code` -> `symbol`
  - `tradeDate` / `date` -> `trade_date`
  - `netBuyAmount5d` -> `northbound_net_buy_5d`
  - `holdingChange5d` -> `northbound_holding_change_5d`

## Known Limitations And Fallback List
- dynamic web announcements and capital-flow endpoints are `dynamic_web`
  - fallback: `manual_*_import`
- official northbound source is better but still needs schema monitoring
  - fallback: manual import from exchange/terminal export
- market bars can be sourced from API-like providers, but local canonical CSV remains the safest replay fallback
