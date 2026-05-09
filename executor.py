"""Notification-only executor: prints the full order plan so the user can place it manually."""
from __future__ import annotations

from risk import Position


class Executor:
    def __init__(self, leverage_cap: int = 10):
        self.leverage_cap = leverage_cap

    def submit(self, pos: Position) -> dict:
        side = "BUY" if pos.direction == "LONG" else "SELL"
        opp = "SELL" if side == "BUY" else "BUY"
        lev = max(1, min(int(round(pos.leverage)) + 1, self.leverage_cap))

        plan = {
            "symbol": pos.pair,
            "direction": pos.direction,
            "leverage_x": lev,
            "qty": round(pos.qty, 6),
            "notional_usd": round(pos.notional, 2),
            "entry_side": side,
            "entry_type": "MARKET",
            "stop_loss":   {"side": opp, "stopPrice": round(pos.stop, 6),         "type": "STOP_MARKET",        "reduceOnly": True},
            "take_profit": {"side": opp, "stopPrice": round(pos.take_profit, 6),  "type": "TAKE_PROFIT_MARKET", "reduceOnly": True},
            "risk_usd": round(pos.risk_usd, 2),
            "reward_usd": round(pos.reward_usd, 2),
            "rr": round(pos.rr, 2),
        }
        print("[ORDER PLAN — place manually on Binance]")
        for k, v in plan.items():
            print(f"   {k}: {v}")
        return {"plan": plan}
