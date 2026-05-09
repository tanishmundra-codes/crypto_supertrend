"""Entry point: scan -> evaluate -> rank -> notify (manual execution)."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from backtest import backtest
from executor import Executor
from risk import size_position
from scanner import DEFAULT_PAIRS, scan
from strategy import evaluate


LOG_DIR = Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)
SIGNAL_LOG = LOG_DIR / "signals.jsonl"
SEEN_FILE = LOG_DIR / "seen.json"

ENV_FILE = Path(__file__).parent / ".env"
if ENV_FILE.exists():
    for raw in ENV_FILE.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _load_seen() -> set[str]:
    if SEEN_FILE.exists():
        try:
            return set(json.loads(SEEN_FILE.read_text()))
        except Exception:  # noqa: BLE001
            return set()
    return set()


def _save_seen(seen: set[str]) -> None:
    SEEN_FILE.write_text(json.dumps(sorted(seen)))


def _notify_macos(title: str, message: str) -> None:
    if not shutil.which("osascript"):
        return
    safe_title = title.replace('"', "'")
    safe_msg = message.replace('"', "'")
    subprocess.run(
        ["osascript", "-e",
         f'display notification "{safe_msg}" with title "{safe_title}" sound name "Glass"'],
        check=False,
    )
    sound = "/System/Library/Sounds/Glass.aiff"
    if shutil.which("afplay") and os.path.exists(sound):
        subprocess.Popen(["afplay", sound], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _notify_termux(title: str, message: str) -> None:
    if not shutil.which("termux-notification"):
        return
    subprocess.run(
        ["termux-notification", "--title", title, "--content", message,
         "--priority", "high", "--sound"],
        check=False,
    )


def _notify_telegram(title: str, message: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return
    try:
        import urllib.parse
        import urllib.request
        text = f"*{title}*\n```\n{message}\n```"
        data = urllib.parse.urlencode({
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "Markdown",
        }).encode()
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        req = urllib.request.Request(url, data=data)
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:  # noqa: BLE001
        print(f"[telegram] notify failed: {e}")


def _notify_all(title: str, message: str) -> None:
    _notify_macos(title, message)
    _notify_termux(title, message)
    _notify_telegram(title, message)


def _alert_message(s, pos) -> tuple[str, str]:
    title = f"{s.direction} {s.pair.split(':')[0]}"
    body = (
        f"Entry {s.entry:.4f}  SL {s.stop:.4f}  TP {s.take_profit:.4f}\n"
        f"Qty {pos.qty:.4f}  Lev ~{pos.leverage:.1f}x  Risk ${pos.risk_usd:.2f}  RR {s.rr:.2f}"
    )
    return title, body


def run_once(pairs, equity, risk_pct, alert=False, seen: set[str] | None = None):
    if seen is None:
        seen = _load_seen()
    pairs = list(pairs)
    signals = []
    for pair, ltf_df, htf_df in scan(pairs):
        sig = evaluate(pair, ltf_df, htf_df)
        if sig:
            signals.append(sig)

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    if not signals:
        print(f"[{ts}] scan: no setups across {len(pairs)} pairs")
        return None

    fresh = []
    for s in signals:
        key = f"{s.pair}@{s.timestamp}"
        if key not in seen:
            fresh.append((key, s))

    signals.sort(key=lambda s: (s.rr, -abs(s.entry - s.stop) / s.atr), reverse=True)
    best = signals[0]
    pos = size_position(best, equity_usd=equity, risk_pct=risk_pct)

    print(f"\n[{ts}] === BEST SETUP ===")
    print(json.dumps(best.as_dict(), indent=2))
    print("=== POSITION SIZING ===")
    print(json.dumps(pos.as_dict(), indent=2))

    if fresh:
        Executor().submit(pos)
        for key, s in fresh:
            spos = size_position(s, equity_usd=equity, risk_pct=risk_pct)
            line = json.dumps({"ts": ts, **s.as_dict(), "position": spos.as_dict()})
            with SIGNAL_LOG.open("a") as f:
                f.write(line + "\n")
            seen.add(key)
            if alert:
                title, body = _alert_message(s, spos)
                _notify_all(title, body)
                print(f"[ALERT] {title} | {body.replace(chr(10), '  ')}")
        _save_seen(seen)
    else:
        print("[scan] signal already alerted, skipping")

    print("=== ALL QUALIFIED ===")
    for s in signals:
        marker = "*" if f"{s.pair}@{s.timestamp}" not in {k for k, _ in fresh} else " "
        print(f" {marker}{s.pair:18s} {s.direction:5s} entry={s.entry:.4f} stop={s.stop:.4f} tp={s.take_profit:.4f} rr={s.rr:.2f}")
    return best


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--equity", type=float, default=100.0)
    p.add_argument("--risk", type=float, default=0.015, help="risk per trade as fraction of equity")
    p.add_argument("--pairs", nargs="*", default=DEFAULT_PAIRS)
    p.add_argument("--loop", type=int, default=0, help="seconds between scans (0 = run once)")
    p.add_argument("--alert", action="store_true", help="macOS desktop notification on new signals")
    p.add_argument("--backtest", metavar="SYMBOL", help="run a backtest on this symbol instead")
    p.add_argument("--test-alert", action="store_true",
                   help="fire a single test notification to all configured channels and exit")
    args = p.parse_args()

    if args.test_alert:
        _notify_all("Supertrend test", "If you received this on macOS, Termux, or Telegram — alerts are wired up.")
        print("test alert dispatched")
        return

    if args.backtest:
        from scanner import fetch_ohlcv, make_exchange
        ex = make_exchange()
        ltf = fetch_ohlcv(ex, args.backtest, "15m", 1500)
        htf = fetch_ohlcv(ex, args.backtest, "1h", 1500)
        result = backtest(ltf, htf, rr=2.0, risk_pct=args.risk, starting_equity=args.equity)
        compact = {k: v for k, v in result.items() if k != "trade_log"}
        print(json.dumps(compact, indent=2))
        print(f"\nFirst 5 trades: {json.dumps(result['trade_log'][:5], indent=2)}")
        print(f"Last 5 trades:  {json.dumps(result['trade_log'][-5:], indent=2)}")
        return

    if args.loop <= 0:
        run_once(args.pairs, args.equity, args.risk, alert=args.alert)
        return
    seen = _load_seen()
    print(f"[loop] starting, every {args.loop}s, alerts={'on' if args.alert else 'off'}, "
          f"pairs={len(args.pairs)}, equity=${args.equity}, risk={args.risk*100:.1f}%")
    while True:
        try:
            run_once(args.pairs, args.equity, args.risk, alert=args.alert, seen=seen)
        except Exception as e:  # noqa: BLE001
            print("[loop] error:", e)
        time.sleep(args.loop)


if __name__ == "__main__":
    main()
