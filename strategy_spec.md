# A 股自动选股系统策略规范 V1

## 1. Strategy Objective

Build a config-driven A-share stock selection system that produces:

- provisional daily candidates
- verified final candidates
- replay / backtest reports
- paper-trading order previews

The system does not connect to any real broker in V1.

## 2. Core Logic

The strategy is strictly organized into three parts:

1. `业绩驱动`
2. `资金行为`
3. `技术结构`

### 2.1 Performance Driver

Hard requirements:

- `net_profit_yoy_lower >= performance.min_net_profit_yoy_lower`
- growth reason must indicate sustainable drivers such as:
  - `demand_expansion`
  - `product_mix_upgrade`
  - `margin_improve`
  - `scale_effect`
- names dominated by `non_recurring_dominant` or pure `base_effect` should not pass the primary filter

### 2.2 Capital Behavior

Capital fields are mandatory but finalized only through next-day verification.

Default gate requirements:

- `volume_ratio` in configured range
- `turnover_pct` in configured range
- reject if `volume_ratio` exceeds configured hard reject threshold
- prefer positive 5-day main-force or northbound behavior when available

### 2.3 Technical Structure

Technical fields are mandatory but finalized only through next-day verification.

Default gate requirements:

- `close > MA5`
- `MA5 > MA10 > MA20`
- breakout with volume confirmation
- reject obvious overextension / chasing patterns

## 3. State Machine

- `SEEDED`
- `PASSED_PRIMARY`
- `PENDING_SECONDARY`
- `APPROVED`
- `REJECTED`
- `EXPIRED`
- `MANUAL_REVIEW_REQUIRED`
- `PAPER_ORDER_QUEUED`
- `PAPER_ORDER_SKIPPED`

## 4. Verification Policy

- Capital and technical verification must use same-source or explicitly compatible source groups.
- Missing required verification fields cannot auto-pass.
- If verification data is missing before the configured deadline, the candidate remains `PENDING_SECONDARY`.
- If source conflict exists and cannot be resolved mechanically, the candidate becomes `MANUAL_REVIEW_REQUIRED`.

## 5. Execution Policy

- Only `paper` mode is allowed in V1.
- Default order preview uses `next_open_mock`.
- Default sizing uses `equal_weight_top_n`.
- Any non-paper execution mode must fail at startup.
