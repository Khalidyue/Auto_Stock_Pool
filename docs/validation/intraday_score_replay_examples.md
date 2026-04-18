# Intraday Score Replay Examples

Source artifact:
- [session_frames_20260417.jsonl](F:/Khalid/NEWCODE/Quant/Auto_choosing_A/Auto_Stock_Pool/runtime/replay/intraday/session_frames_20260417.jsonl)

## Example 1: 09:31 Opening Reseal Lifts SZSE.002463 Into WATCH

Event:
- `2026-04-17T09:31:00+08:00`
- symbol: `SZSE.002463`

Score movement:
- total score: `62.17`
- static breakdown:
  - `performance=9.34`
  - `capital=14.06`
  - `technical=14.06`
- dynamic breakdown:
  - `VWAP_HOLD=7.20`
  - `VOL_SURGE=3.53`
  - `TURNOVER_OK=8.00`
  - `FIRST_OPEN_RESEAL=6.00`
- penalty breakdown:
  - all zero

Interpretation:
- the symbol starts with strong premarket support
- early intraday data stays above session VWAP
- turnover is already inside the configured acceptable band
- the first opening shakeout is immediately re-sealed, which adds a dedicated opening-strength bonus

Result:
- `IDLE -> WATCH`

## Example 2: 09:35 Local Break Confirmation Pushes SZSE.002463 Into TRIGGERED

Event:
- `2026-04-17T09:35:00+08:00`
- symbol: `SZSE.002463`

Score movement:
- previous total: `62.17`
- current total: `87.58`
- delta: `+25.40`
- main delta explanation:
  - `dynamic:LOCAL_BREAK_CONFIRM +18.00`
  - `dynamic:VOL_SURGE +6.47`
  - `dynamic:VWAP_HOLD +0.93`

Dynamic breakdown now:
- `VWAP_HOLD=8.13`
- `LOCAL_BREAK_CONFIRM=18.00`
- `VOL_SURGE=10.00`
- `TURNOVER_OK=8.00`
- `FIRST_OPEN_RESEAL=6.00`

Interpretation:
- the bar confirms a local intraday break above the prior local level
- volume ratio reaches the full configured surge zone
- the move still holds above VWAP, so the score delta is not just breakout-driven, it is also participation-confirmed

Result:
- `WATCH -> TRIGGERED`

## Example 3: 10:10 Second Open Failure Forces SZSE.002463 Into DEFENSE

Event:
- `2026-04-17T10:10:00+08:00`
- symbol: `SZSE.002463`

Score movement:
- previous total: `87.58`
- current total: `28.01`
- delta: `-59.57`
- main delta explanation:
  - `dynamic:FIRST_OPEN_RESEAL -6.00`
  - `dynamic:LOCAL_BREAK_CONFIRM -18.00`
  - `dynamic:VWAP_HOLD -8.13`
  - `penalty:SECOND_OPEN_FAIL -12.00`
  - `penalty:PULLBACK_PRESSURE -7.44`
  - `penalty:DEFENSE_STATE -8.00`

Penalty breakdown:
- `SECOND_OPEN_FAIL=12.00`
- `PULLBACK_PRESSURE=7.44`
- `DEFENSE_STATE=8.00`

Interpretation:
- the move loses VWAP support
- the local break is no longer confirmed
- the symbol has already stretched high enough to count as a failed second opening attempt
- pullback from the session high crosses the configured defense pressure zone

Result:
- `TRIGGERED -> DEFENSE`

## Example 4: 09:38 SZSE.001309 Becomes a Cleaner WATCH Candidate

Event:
- `2026-04-17T09:38:00+08:00`
- symbol: `SZSE.001309`

Score movement:
- previous total: `41.63`
- current total: `58.61`
- delta: `+16.98`
- main delta explanation:
  - `dynamic:TURNOVER_OK +8.00`
  - `dynamic:VOL_SURGE +4.71`
  - `dynamic:VWAP_HOLD +4.27`

Interpretation:
- the symbol is still weaker than the core trigger candidate
- but it cleans up into a valid watch setup once turnover enters range and volume participation improves

Result:
- `IDLE -> WATCH`
