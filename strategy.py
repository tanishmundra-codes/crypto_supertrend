"""Supertrend-centred strategy with multi-timeframe + volume + RSI confirmation.

LONG entry (all must hold on the closed signal candle):
  1. 1h Supertrend direction = UP (htf trend filter)
  2. 15m Supertrend just flipped UP (this candle dir = +1, prior = -1)  OR
     15m Supertrend already UP and price pulled back to within 0.5*ATR of the line
  3. Close > EMA200 on 15m  (long-term bias)
  4. RSI(14) on 15m between 45 and 75  (momentum, not over-extended)
  5. Volume on signal candle > 1.2x SMA20 of volume

SHORT is the mirror.

Exit / risk:
  Stop loss  = Supertrend line at signal close, padded by 0.25*ATR for buffer
  Take profit = entry +/- 2.0 * |entry - stop|  (R:R = 1:2 minimum)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

import pandas as pd

from indicators import ema, rsi, supertrend


Direction = Literal["LONG", "SHORT"]


@dataclass
class Signal:
    pair: str
    direction: Direction
    entry: float
    stop: float
    take_profit: float
    rr: float
    atr: float
    reasons: list[str]
    timestamp: pd.Timestamp

    def as_dict(self) -> dict:
        return {
            "pair": self.pair,
            "direction": self.direction,
            "entry": round(self.entry, 6),
            "stop": round(self.stop, 6),
            "take_profit": round(self.take_profit, 6),
            "risk_reward": round(self.rr, 2),
            "atr": round(self.atr, 6),
            "reasons": self.reasons,
            "timestamp": str(self.timestamp),
        }


def _prep(df: pd.DataFrame, st_period=10, st_mult=3.0) -> pd.DataFrame:
    out = supertrend(df, period=st_period, multiplier=st_mult)
    out["ema200"] = ema(out["close"], 200)
    out["rsi"] = rsi(out["close"], 14)
    out["vol_sma20"] = out["volume"].rolling(20).mean()
    return out


def evaluate(
    pair: str,
    ltf: pd.DataFrame,
    htf: pd.DataFrame,
    rr_target: float = 2.0,
    stop_buffer_atr: float = 0.25,
) -> Optional[Signal]:
    """ltf = lower timeframe (15m), htf = higher timeframe (1h). Both OHLCV indexed by timestamp."""
    if len(ltf) < 220 or len(htf) < 220:
        return None

    ltf = _prep(ltf)
    htf = _prep(htf)

    last = ltf.iloc[-1]
    prev = ltf.iloc[-2]
    htf_last = htf.iloc[-1]

    if any(pd.isna(x) for x in (last["ema200"], last["rsi"], last["st"], htf_last["st"])):
        return None

    long_setup = (
        htf_last["st_dir"] == 1
        and last["st_dir"] == 1
        and prev["st_dir"] == -1  # fresh flip on the LTF
        and last["close"] > last["ema200"]
        and 45 <= last["rsi"] <= 75
        and last["volume"] > 1.2 * last["vol_sma20"]
    )
    short_setup = (
        htf_last["st_dir"] == -1
        and last["st_dir"] == -1
        and prev["st_dir"] == 1
        and last["close"] < last["ema200"]
        and 25 <= last["rsi"] <= 55
        and last["volume"] > 1.2 * last["vol_sma20"]
    )

    if not (long_setup or short_setup):
        return None

    entry = float(last["close"])
    a = float(last["atr"])

    if long_setup:
        stop = float(last["st"]) - stop_buffer_atr * a
        risk = entry - stop
        if risk <= 0:
            return None
        tp = entry + rr_target * risk
        direction: Direction = "LONG"
        reasons = [
            "1h Supertrend = UP",
            "15m Supertrend flipped UP this candle",
            "Close above 15m EMA200",
            f"RSI={last['rsi']:.1f} in 45-75 momentum band",
            f"Volume {last['volume']/last['vol_sma20']:.2f}x of SMA20",
        ]
    else:
        stop = float(last["st"]) + stop_buffer_atr * a
        risk = stop - entry
        if risk <= 0:
            return None
        tp = entry - rr_target * risk
        direction = "SHORT"
        reasons = [
            "1h Supertrend = DOWN",
            "15m Supertrend flipped DOWN this candle",
            "Close below 15m EMA200",
            f"RSI={last['rsi']:.1f} in 25-55 momentum band",
            f"Volume {last['volume']/last['vol_sma20']:.2f}x of SMA20",
        ]

    rr = (tp - entry) / (entry - stop) if direction == "LONG" else (entry - tp) / (stop - entry)
    return Signal(
        pair=pair,
        direction=direction,
        entry=entry,
        stop=stop,
        take_profit=tp,
        rr=float(rr),
        atr=a,
        reasons=reasons,
        timestamp=ltf.index[-1],
    )
