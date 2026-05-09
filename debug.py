"""Diagnostic: count how often each filter passes on BTC 15m."""
import pandas as pd

from indicators import ema, rsi, supertrend
from scanner import fetch_ohlcv, make_exchange


ex = make_exchange()
ltf = fetch_ohlcv(ex, "BTC/USDT:USDT", "15m", 1500)
htf = fetch_ohlcv(ex, "BTC/USDT:USDT", "1h", 1500)

ltf = supertrend(ltf, 10, 3.0)
ltf["ema200"] = ema(ltf["close"], 200)
ltf["rsi"] = rsi(ltf["close"], 14)
ltf["vol_sma20"] = ltf["volume"].rolling(20).mean()
htf_st = supertrend(htf, 10, 3.0)["st_dir"]
ltf["htf_dir"] = htf_st.reindex(ltf.index, method="ffill")
ltf["prev_st_dir"] = ltf["st_dir"].shift(1)

n = len(ltf.dropna(subset=["ema200", "rsi", "htf_dir", "prev_st_dir"]))
df = ltf.dropna(subset=["ema200", "rsi", "htf_dir", "prev_st_dir"]).copy()

print(f"usable rows: {n}")
print(f"ltf flips up   : {((df.st_dir==1)&(df.prev_st_dir==-1)).sum()}")
print(f"ltf flips down : {((df.st_dir==-1)&(df.prev_st_dir==1)).sum()}")
print(f"htf up rows    : {(df.htf_dir==1).sum()}")
print(f"htf down rows  : {(df.htf_dir==-1).sum()}")
print(f"close>ema200   : {(df.close>df.ema200).sum()}")

flip_up = (df.st_dir==1) & (df.prev_st_dir==-1)
print("\n--- LONG funnel ---")
print(f"flip up                 : {flip_up.sum()}")
print(f"  + htf up              : {(flip_up & (df.htf_dir==1)).sum()}")
print(f"  + close>ema200        : {(flip_up & (df.htf_dir==1) & (df.close>df.ema200)).sum()}")
print(f"  + 45<=rsi<=75         : {(flip_up & (df.htf_dir==1) & (df.close>df.ema200) & (df.rsi>=45) & (df.rsi<=75)).sum()}")
print(f"  + vol>1.2*sma20       : {(flip_up & (df.htf_dir==1) & (df.close>df.ema200) & (df.rsi>=45) & (df.rsi<=75) & (df.volume>1.2*df.vol_sma20)).sum()}")

flip_dn = (df.st_dir==-1) & (df.prev_st_dir==1)
print("\n--- SHORT funnel ---")
print(f"flip dn                 : {flip_dn.sum()}")
print(f"  + htf dn              : {(flip_dn & (df.htf_dir==-1)).sum()}")
print(f"  + close<ema200        : {(flip_dn & (df.htf_dir==-1) & (df.close<df.ema200)).sum()}")
print(f"  + 25<=rsi<=55         : {(flip_dn & (df.htf_dir==-1) & (df.close<df.ema200) & (df.rsi>=25) & (df.rsi<=55)).sum()}")
print(f"  + vol>1.2*sma20       : {(flip_dn & (df.htf_dir==-1) & (df.close<df.ema200) & (df.rsi>=25) & (df.rsi<=55) & (df.volume>1.2*df.vol_sma20)).sum()}")
