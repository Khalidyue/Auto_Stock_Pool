# Scoring Rules

Premarket scoring has three weighted blocks:

- performance
- technical
- capital

Default weights:

- performance: `0.50`
- technical: `0.25`
- capital: `0.25`

Performance:

- fail-closed when `net_profit_yoy` is missing
- require `net_profit_yoy >= min_net_profit_yoy`
- optional revenue bonus

Technical:

- close above MA5
- MA5 > MA10 > MA20
- 20-day breakout
- breakout with volume
- acceptable recent gain sequence

Capital:

- volume ratio and turnover are the main stable inputs
- low-confidence money-flow fields only add bonus points
- low-confidence fields never act as the sole hard filter
