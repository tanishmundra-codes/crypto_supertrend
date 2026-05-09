"""Show current state for every scanned pair: HTF/LTF Supertrend, RSI, vol ratio,
and which conditions are passing — useful when no fresh signal exists yet."""
import pandas as pd

from indicators import ema, rsi, supertrend
from scanner import DEFAULT_PAIRS, fetch_ohlcv, make_exchange


def state(pair, ltf, htf):
    ltf = supertrend(ltf, 10, 3.0)
    htf_dir = supertrend(htf, 10, 3.0)["st_dir"].iloc[-1]
    ltf["ema200"] = ema(ltf["close"], 200)
    ltf["rsi"] = rsi(ltf["close"], 14)
    ltf["vol_sma20"] = ltf["volume"].rolling(20).mean()
    last = ltf.iloc[-1]
    prev = ltf.iloc[-2]
    fresh_flip_up   = last.st_dir == 1  and prev.st_dir == -1
    fresh_flip_down = last.st_dir == -1 and prev.st_dir == 1
    return {
        "pair": pair,
        "price": float(last.close),
        "htf_dir": "UP" if htf_dir == 1 else "DOWN",
        "ltf_dir": "UP" if last.st_dir == 1 else "DOWN",
        "fresh_flip": "UP" if fresh_flip_up else ("DOWN" if fresh_flip_down else "-"),
        "above_ema200": bool(last.close > last.ema200),
        "rsi": round(float(last.rsi), 1),
        "vol_x_sma20": round(float(last.volume / last.vol_sma20), 2) if last.vol_sma20 else None,
        "st_line": round(float(last.st), 4),
        "atr": round(float(last.atr), 4),
        "aligned": (last.st_dir == htf_dir),  # both timeframes agree
    }


def main():
    ex = make_exchange()
    rows = []
    for sym in DEFAULT_PAIRS:
        try:
            ltf = fetch_ohlcv(ex, sym, "15m", 400)
            htf = fetch_ohlcv(ex, sym, "1h", 400)
            rows.append(state(sym, ltf, htf))
        except Exception as e:  # noqa: BLE001
            print(f"{sym}: {e}")
    df = pd.DataFrame(rows)
    cols = ["pair", "price", "htf_dir", "ltf_dir", "fresh_flip", "above_ema200", "rsi", "vol_x_sma20", "aligned"]
    print(df[cols].to_string(index=False))


if __name__ == "__main__":
    main()
