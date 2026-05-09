"""Position sizing for $100 futures account."""
from __future__ import annotations

from dataclasses import dataclass

from strategy import Signal


@dataclass
class Position:
    pair: str
    direction: str
    entry: float
    stop: float
    take_profit: float
    qty: float          # base-asset size (e.g. BTC)
    notional: float     # qty * entry, in USD
    leverage: float     # required leverage given account equity
    risk_usd: float
    reward_usd: float
    rr: float

    def as_dict(self) -> dict:
        return {
            "pair": self.pair,
            "direction": self.direction,
            "entry": round(self.entry, 6),
            "stop": round(self.stop, 6),
            "take_profit": round(self.take_profit, 6),
            "qty": round(self.qty, 6),
            "notional_usd": round(self.notional, 2),
            "leverage_x": round(self.leverage, 2),
            "risk_usd": round(self.risk_usd, 2),
            "reward_usd": round(self.reward_usd, 2),
            "rr": round(self.rr, 2),
        }


def size_position(
    signal: Signal,
    equity_usd: float = 100.0,
    risk_pct: float = 0.015,   # 1.5% per trade -> $1.50 risk on $100
    max_leverage: float = 20.0,
) -> Position:
    risk_usd = equity_usd * risk_pct
    risk_per_unit = abs(signal.entry - signal.stop)
    qty = risk_usd / risk_per_unit
    notional = qty * signal.entry
    leverage = notional / equity_usd

    if leverage > max_leverage:
        # Cap leverage; risk shrinks proportionally rather than blowing the cap.
        scale = max_leverage / leverage
        qty *= scale
        notional *= scale
        leverage = max_leverage
        risk_usd = qty * risk_per_unit

    reward_per_unit = abs(signal.take_profit - signal.entry)
    reward_usd = qty * reward_per_unit
    rr = reward_usd / risk_usd if risk_usd > 0 else 0.0

    return Position(
        pair=signal.pair,
        direction=signal.direction,
        entry=signal.entry,
        stop=signal.stop,
        take_profit=signal.take_profit,
        qty=qty,
        notional=notional,
        leverage=leverage,
        risk_usd=risk_usd,
        reward_usd=reward_usd,
        rr=rr,
    )
