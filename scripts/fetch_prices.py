"""Step 2 - Daily prices from Yahoo Finance (yfinance) for all constituents + SPY + RSP.

Outputs (wide tables, rows = trading dates, columns = Yahoo tickers)
- data/prices_adjclose.csv.gz : close adjusted for splits AND dividends -> total-return series
- data/prices_close.csv.gz    : close adjusted for splits only (used with data/splits.csv to rebuild
                                the raw historical price for point-in-time market cap)
- data/splits.csv             : ticker, date, ratio
Tickers that fail after retries are listed in the manifest (the checker reads it).
"""
from __future__ import annotations

import time

import pandas as pd
import yfinance as yf

from common import DATA, update_manifest

START = "2013-01-01"
BENCHMARKS = ["SPY", "RSP"]
CHUNK = 50


def download(tickers: list[str], auto_adjust: bool) -> pd.DataFrame:
    df = yf.download(tickers, start=START, auto_adjust=auto_adjust, actions=False,
                     group_by="column", progress=False, threads=True)
    close = df["Close"] if isinstance(df.columns, pd.MultiIndex) else df[["Close"]].rename(columns={"Close": tickers[0]})
    return close


def fetch_all(tickers: list[str], auto_adjust: bool) -> pd.DataFrame:
    frames = []
    for i in range(0, len(tickers), CHUNK):
        batch = tickers[i:i + CHUNK]
        for attempt in range(3):
            try:
                frames.append(download(batch, auto_adjust))
                break
            except Exception as exc:  # network / rate limit
                print(f"batch {i} attempt {attempt + 1} failed: {exc}")
                time.sleep(10 * (attempt + 1))
        time.sleep(2)
    out = pd.concat(frames, axis=1)
    out = out.loc[:, ~out.columns.duplicated()]
    # retry tickers that came back empty, one by one
    missing = [t for t in tickers if t not in out.columns or out[t].dropna().empty]
    for t in missing:
        try:
            s = download([t], auto_adjust)
            if not s.dropna(how="all").empty:
                out[t] = s.iloc[:, 0]
        except Exception as exc:
            print(f"retry {t} failed: {exc}")
        time.sleep(1)
    out.index = pd.to_datetime(out.index).date
    out.index.name = "date"
    return out.sort_index()[sorted(out.columns)]


def main() -> None:
    cons = pd.read_csv(DATA / "constituents.csv")
    tickers = sorted(set(cons["yahoo_ticker"]).union(BENCHMARKS))

    adj = fetch_all(tickers, auto_adjust=True)
    close = fetch_all(tickers, auto_adjust=False)
    adj.to_csv(DATA / "prices_adjclose.csv.gz", float_format="%.4f")
    close.to_csv(DATA / "prices_close.csv.gz", float_format="%.4f")

    rows = []
    for t in tickers:
        try:
            s = yf.Ticker(t).splits
            for d, r in s.items():
                rows.append({"ticker": t, "date": pd.Timestamp(d).date(), "ratio": float(r)})
        except Exception as exc:
            print(f"splits {t} failed: {exc}")
    pd.DataFrame(rows, columns=["ticker", "date", "ratio"]).to_csv(DATA / "splits.csv", index=False)

    failed = [t for t in tickers if t not in adj.columns or adj[t].dropna().empty]
    update_manifest("prices", {
        "source": "Yahoo Finance via yfinance",
        "start": START,
        "first_date": str(adj.index.min()),
        "last_date": str(adj.index.max()),
        "n_dates": int(len(adj)),
        "n_tickers_requested": len(tickers),
        "n_tickers_ok": len(tickers) - len(failed),
        "failed_tickers": failed,
        "n_split_events": len(rows),
    })
    print(f"prices: {len(adj)} dates x {adj.shape[1]} tickers | failed: {failed}")


if __name__ == "__main__":
    main()
