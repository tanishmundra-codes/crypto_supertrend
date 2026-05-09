"""Lightweight bar-by-bar backtest of the Supertrend strategy on a single pair."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from indicators import ema, rsi, supertrend


@dataclass
class Trade:
    direction: str
    entry_ts: pd.Timestamp
    entry: float
    stop: float
    tp: float
    exit_ts: pd.Timestamp | None = None
    exit_price: float | None = None
    outcome: str | None = None  # "tp", "sl", "open"


def backtest(
    ltf: pd.DataFrame,
    htf: pd.DataFrame,
    rr: float = 2.0,
    risk_pct: float = 0.015,
    starting_equity: float = 100.0,
) -> dict:
    ltf = supertrend(ltf, 10, 3.0)
    ltf["ema200"] = ema(ltf["close"], 200)
    ltf["rsi"] = rsi(ltf["close"], 14)
    ltf["vol_sma20"] = ltf["volume"].rolling(20).mean()

    htf_st = supertrend(htf, 10, 3.0)["st_dir"]
    # forward-fill HTF direction onto the LTF index
    ltf["htf_dir"] = htf_st.reindex(ltf.index, method="ffill")

    trades: list[Trade] = []
    open_trade: Trade | None = None
    equity = starting_equity
    equity_curve = []

    for i in range(2, len(ltf)):
        row = ltf.iloc[i]
        prev = ltf.iloc[i - 1]

        if open_trade is not None:
            if open_trade.direction == "LONG":
                if row["low"] <= open_trade.stop:
                    open_trade.exit_ts = row.name
                    open_trade.exit_price = open_trade.stop
                    open_trade.outcome = "sl"
                elif row["high"] >= open_trade.tp:
                    open_trade.exit_ts = row.name
                    open_trade.exit_price = open_trade.tp
                    open_trade.outcome = "tp"
            else:
                if row["high"] >= open_trade.stop:
                    open_trade.exit_ts = row.name
                    open_trade.exit_price = open_trade.stop
                    open_trade.outcome = "sl"
                elif row["low"] <= open_trade.tp:
                    open_trade.exit_ts = row.name
                    open_trade.exit_price = open_trade.tp
                    open_trade.outcome = "tp"

            if open_trade.outcome:
                pnl_pct = risk_pct * (rr if open_trade.outcome == "tp" else -1)
                equity *= 1 + pnl_pct
                trades.append(open_trade)
                open_trade = None

        equity_curve.append((row.name, equity))

        if open_trade is not None:
            continue
        if pd.isna(row["ema200"]) or pd.isna(row["rsi"]) or pd.isna(row["htf_dir"]):
            continue

        long_setup = (
            row["htf_dir"] == 1
            and row["st_dir"] == 1 and prev["st_dir"] == -1
            and row["close"] > row["ema200"]
            and 45 <= row["rsi"] <= 75
            and row["volume"] > 1.2 * row["vol_sma20"]
        )
        short_setup = (
            row["htf_dir"] == -1
            and row["st_dir"] == -1 and prev["st_dir"] == 1
            and row["close"] < row["ema200"]
            and 25 <= row["rsi"] <= 55
            and row["volume"] > 1.2 * row["vol_sma20"]
        )

        if long_setup:
            stop = row["st"] - 0.25 * row["atr"]
            risk = row["close"] - stop
            if risk <= 0:
                continue
            open_trade = Trade("LONG", row.name, row["close"], stop, row["close"] + rr * risk)
        elif short_setup:
            stop = row["st"] + 0.25 * row["atr"]
            risk = stop - row["close"]
            if risk <= 0:
                continue
            open_trade = Trade("SHORT", row.name, row["close"], stop, row["close"] - rr * risk)

    closed = [t for t in trades if t.outcome in ("tp", "sl")]
    wins = sum(1 for t in closed if t.outcome == "tp")
    losses = sum(1 for t in closed if t.outcome == "sl")
    n = len(closed)
    return {
        "trades": n,
        "wins": wins,
        "losses": losses,
        "win_rate": (wins / n) if n else 0.0,
        "expectancy_R": (wins * rr - losses) / n if n else 0.0,
        "final_equity": round(equity, 2),
        "return_pct": round((equity / starting_equity - 1) * 100, 2),
        "trade_log": [
            {
                "dir": t.direction,
                "entry_ts": str(t.entry_ts),
                "exit_ts": str(t.exit_ts),
                "entry": round(t.entry, 4),
                "exit": round(t.exit_price or 0, 4),
                "outcome": t.outcome,
            }
            for t in closed
        ],
    }
