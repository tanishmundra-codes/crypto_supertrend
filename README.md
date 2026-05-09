# Supertrend Crypto Futures System

Multi-timeframe Supertrend strategy with EMA200, RSI and volume confirmations.
Built for a $100 USDT-M futures account on Binance.

## Layout
- `indicators.py` — Supertrend, EMA, RSI, ATR (vectorised, pandas).
- `strategy.py` — signal generation (`evaluate(pair, ltf, htf)` -> `Signal | None`).
- `risk.py` — position sizing for a $100 account, leverage capped.
- `scanner.py` — public OHLCV fetch via `ccxt.binanceusdm` (no key needed).
- `backtest.py` — bar-by-bar simulation, R-multiple equity curve.
- `executor.py` — paper/live order submission (market entry + STOP_MARKET + TAKE_PROFIT_MARKET).
- `main.py` — CLI: scan, run once, loop, or backtest.

## Quick start
```bash
.venv/bin/python main.py                       # one scan, paper mode
.venv/bin/python main.py --loop 300            # rescan every 5 min
.venv/bin/python main.py --backtest BTC/USDT:USDT
BINANCE_API_KEY=… BINANCE_API_SECRET=… \
  .venv/bin/python main.py --live              # live execution
```

## Strategy summary
LONG: 1h Supertrend up AND 15m Supertrend just flipped up AND price > 15m EMA200
AND RSI in 45-75 AND volume > 1.2× SMA20. Stop = Supertrend line − 0.25·ATR,
take-profit = entry + 2·risk. SHORT is the mirror.

## Risk
- 1.5% risk per trade ($1.50 on $100)
- Leverage auto-capped at 20× (override in `risk.py`)
- Hard 1:2 minimum R:R enforced by stop/TP construction

## TradingView integration
The same logic is portable to a Pine v5 strategy script; webhook alerts
should POST to a small Flask endpoint that calls `executor.Executor.submit`.
