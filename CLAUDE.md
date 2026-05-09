# CLAUDE.md — operating guide for this repo

This is a personal Supertrend scanner for Binance USDT-M perp futures.
Account: ~$100, 10x leverage cap on Binance, **1.5% risk per trade**, prefers **safe play**.

When the user opens this project, default to: scan → report fresh signals → size for $100 / 10x → log trades on request.

---

## How to scan (do this every time the user asks "any signals?" / "scan now")

The default 11 pairs in `scanner.py` are too narrow — the strategy's fresh-flip filter rarely fires. **Always scan the full active perp list** unless the user says otherwise.

```bash
# 1. Dump all active USDT-M perps to a temp file
.venv/bin/python -c "
import ccxt
ex = ccxt.binanceusdm({'enableRateLimit': True})
ex.load_markets()
syms = [s for s, m in ex.markets.items() if m.get('swap') and m.get('quote') == 'USDT' and m.get('active')]
print(' '.join(syms))
" > /tmp/all_pairs.txt

# 2. Run the scan (zsh: use ${=PAIRS} for word-split)
PAIRS=$(cat /tmp/all_pairs.txt) && .venv/bin/python main.py --pairs ${=PAIRS} 2>&1 | tail -80
```

**Critical zsh gotcha:** `--pairs $PAIRS` (unquoted) on macOS zsh does NOT word-split — it passes everything as one symbol. Always use `${=PAIRS}`.

A typical scan takes ~3–5 minutes (rate-limited). Output ends with `=== ALL QUALIFIED ===` listing every pair that passed all 5 filters.

## Strategy (don't change without backtesting)

5 conditions, all must hold on the closed candle:
1. 1h Supertrend = direction (UP for LONG, DOWN for SHORT)
2. 15m Supertrend **just flipped** this candle (`prev = -dir, last = +dir`)
3. Close > EMA200 (LONG) / Close < EMA200 (SHORT)
4. RSI(14) in 45–75 (LONG) / 25–55 (SHORT)
5. Volume > 1.2× SMA20

**Signal lifetime = ONE 15m candle.** After that the flip is no longer "fresh" and the strategy returns None. If user asks about a signal more than 15 min old, it's already aged out — re-scan.

The docstring at `strategy.py:6-7` mentions a pullback path that is **not implemented**. Don't add it without a backtest first — adding pullback entries weakens the edge in choppy markets and breaks the volume filter (pullbacks = lower volume).

## Sizing for $100 account / 10x cap

Leverage is a **ceiling**, position size is the actual risk knob.

```
risk_usd     = equity × 0.015           # $1.50 on $100
qty          = risk_usd / (entry - stop) for LONG
notional     = qty × entry
margin (10x) = notional / 10
```

Set Binance leverage to **10x isolated**. Margin used is small (~$5–10 per trade), the 10x just gives liquidation buffer.

Never recommend the "max 10x notional" mode — that's $990 deployed = 24%+ account drawdown if SL hits. Always lead with the 1.5% risk-controlled sizing.

## Stop management rules (the user asks about this often)

- **Don't move SL to break-even before +1R.** 15m ATR is typically 1–1.5% of price, so SL at entry is ~1 ATR away — high probability of getting wicked out on noise.
- **Best trail = the live 15m Supertrend line.** It's the strategy-native invalidation level. Re-fetch with `supertrend(df, 10, 3.0)` and use `out["st"].iloc[-1]`.
- **Ratchet schedule:**
  - Price hits +1R → move SL to entry (true BE).
  - Price hits +1.5R → move SL to +0.5R.
  - Always keep SL ≤ live Supertrend line (whichever is tighter).

## Slippage check before entry

Signal entry = candle close. By the time the user sees it, price has moved. Always run:

```python
import ccxt
ex = ccxt.binanceusdm({'enableRateLimit': True}); ex.load_markets()
last = ex.fetch_ticker('SYMBOL/USDT:USDT')['last']
slip_pct = (last - signal_entry) / signal_entry * 100
```

- Slip ≤ 0.5% → take it; recompute qty so `risk_usd` stays at $1.50 against the new entry.
- Slip > 0.5% → **skip**, the RR has degraded too much.

## Logging trades to log.md

`log.md` is the running journal. Update it when the user says any of:
- "log <pair>" / "log this trade" → append entry to **Open trades**
- "trade closed" / "<pair> hit TP/SL" / pastes a Binance close-position screenshot → move from Open to **Closed trades**

For each closed trade record: date, pair, direction, entry, exit, qty, realized P/L, balance before → after, brief setup note (RSI / vol / which candle flipped). Then **recompute the Summary table** (balance, realized P/L, win rate, avg win/loss, profit factor).

Keep entries terse — this is a journal, not a essay. One block per trade, mirror the existing format.

## Common user phrasings → actions

| User says | Do |
|---|---|
| "any signal" / "scan" / "check setups" | Run wide scan (all-perps recipe above). Report fresh signals only. |
| "size it for me" / "what qty" | Compute risk-based qty for $100 / 1.5% risk. Show notional, margin at 10x, $ at risk, $ at TP. |
| "should I move SL to entry" | Check live price vs +1R threshold. If <1R, recommend trailing to live Supertrend line instead. |
| "log <pair>" / paste screenshot | Append to `log.md`, recompute Summary. |
| "is the strategy broken" | No — it's strict by design. Wider pair list is the lever, not loosening filters. |

## Files

- `main.py` — CLI entry. `--pairs`, `--equity`, `--risk`, `--loop`, `--alert`, `--backtest`.
- `scanner.py` — `scan(pairs)` generator yielding `(sym, ltf_df, htf_df)`.
- `strategy.py` — `evaluate(pair, ltf, htf) → Signal | None`. The 5-filter logic.
- `indicators.py` — Supertrend, EMA, RSI, ATR. Canonical implementations, don't touch.
- `risk.py` — `size_position(signal, equity, risk_pct)`.
- `executor.py` — order-plan printer / paper exec.
- `log.md` — trade journal (this is what you maintain on user request).
- `logs/signals.jsonl` — auto-appended by main.py for any fresh-deduped signal.
- `logs/seen.json` — dedupe keys so the same signal doesn't fire twice.

## Don'ts

- Don't loosen the strategy without a backtest. Especially: don't add the unimplemented pullback branch.
- Don't recommend max-leverage mode ($990 notional). Always 1.5% risk first.
- Don't move SL to entry before +1R. Trail with Supertrend.
- Don't take signals more than 0.5% slipped from candle close — the RR is gone.
