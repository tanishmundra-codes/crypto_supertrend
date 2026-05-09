"""Multi-pair scanner. Pulls OHLCV from Binance USDT-M futures via ccxt (public)."""
from __future__ import annotations

import time
from typing import Iterable

import ccxt
import pandas as pd


DEFAULT_PAIRS = [
    "BTC/USDT:USDT",
    "ETH/USDT:USDT",
    "SOL/USDT:USDT",
    "BNB/USDT:USDT",
    "XRP/USDT:USDT",
    "DOGE/USDT:USDT",
    "AVAX/USDT:USDT",
    "LINK/USDT:USDT",
    "ARB/USDT:USDT",
    "SUI/USDT:USDT",
    "TRX/USDT:USDT",
]


def make_exchange() -> ccxt.binance:
    ex = ccxt.binanceusdm({"enableRateLimit": True})
    ex.load_markets()
    return ex


def fetch_ohlcv(ex, symbol: str, timeframe: str, limit: int = 500) -> pd.DataFrame:
    raw = ex.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
    df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "volume"])
    df["ts"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df = df.set_index("ts")
    return df


def scan(
    pairs: Iterable[str] = DEFAULT_PAIRS,
    ltf: str = "15m",
    htf: str = "1h",
    limit: int = 400,
):
    """Yields (pair, ltf_df, htf_df) tuples. Caller runs strategy.evaluate."""
    ex = make_exchange()
    for sym in pairs:
        try:
            ltf_df = fetch_ohlcv(ex, sym, ltf, limit=limit)
            htf_df = fetch_ohlcv(ex, sym, htf, limit=limit)
            yield sym, ltf_df, htf_df
            time.sleep(ex.rateLimit / 1000.0)
        except Exception as e:  # noqa: BLE001
            print(f"[scan] {sym} failed: {e}")
            continue
