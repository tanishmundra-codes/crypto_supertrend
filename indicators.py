"""Vectorised indicators used by the strategy."""
from __future__ import annotations

import numpy as np
import pandas as pd


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [(high - low), (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()


def supertrend(df: pd.DataFrame, period: int = 10, multiplier: float = 3.0) -> pd.DataFrame:
    """Canonical Supertrend.

    Returns the dataframe with: st (line), st_dir (1=up, -1=down), atr.
    """
    high, low, close = df["high"], df["low"], df["close"]
    a = atr(df, period)
    hl2 = (high + low) / 2.0
    basic_upper = hl2 + multiplier * a
    basic_lower = hl2 - multiplier * a

    n = len(df)
    final_upper = np.full(n, np.nan)
    final_lower = np.full(n, np.nan)
    direction = np.ones(n, dtype=int)
    st = np.full(n, np.nan)

    first = a.first_valid_index()
    if first is None:
        out = df.copy()
        out["st"] = st
        out["st_dir"] = direction
        out["atr"] = a
        return out
    start = df.index.get_loc(first)

    final_upper[start] = basic_upper.iloc[start]
    final_lower[start] = basic_lower.iloc[start]
    direction[start] = 1
    st[start] = final_lower[start]

    closes = close.values
    bu = basic_upper.values
    bl = basic_lower.values

    for i in range(start + 1, n):
        if bu[i] < final_upper[i - 1] or closes[i - 1] > final_upper[i - 1]:
            final_upper[i] = bu[i]
        else:
            final_upper[i] = final_upper[i - 1]

        if bl[i] > final_lower[i - 1] or closes[i - 1] < final_lower[i - 1]:
            final_lower[i] = bl[i]
        else:
            final_lower[i] = final_lower[i - 1]

        if direction[i - 1] == 1:
            direction[i] = -1 if closes[i] < final_lower[i] else 1
        else:
            direction[i] = 1 if closes[i] > final_upper[i] else -1

        st[i] = final_lower[i] if direction[i] == 1 else final_upper[i]

    out = df.copy()
    out["st"] = st
    out["st_dir"] = direction
    out["atr"] = a
    return out


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False, min_periods=period).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))
