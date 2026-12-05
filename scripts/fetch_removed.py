"""Step 5 - Companies removed from the S&P 500 since 2014 (for survivorship-free backtests).

From data/constituent_changes.csv, collect tickers removed since 2014 that are not current members, then
- prices from Yahoo Finance (yfinance) when Yahoo still has them (delisted names often missing),
- SEC fundamentals and SIC industry code when the ticker resolves to a CIK in SEC's ticker file.
Outputs
- data/removed_metadata.csv        : ticker, name, removal_date, cik, sic, sic_description, has_prices, has_fundamentals
- data/prices_removed_adjclose.csv.gz, data/prices_removed_close.csv.gz, data/splits_removed.csv
- data/fundamentals_removed_long.csv.gz
"""
from __future__ import annotations

import time

import pandas as pd
import requests
import yfinance as yf

from common import DATA, SEC_UA, update_manifest
from fetch_fundamentals import CONCEPTS, KEEP_FORMS, get_json
from fetch_prices import fetch_all

START = "2014-01-01"


def main() -> None:
    chg = pd.read_csv(DATA / "constituent_changes.csv")
    cur = set(pd.read_csv(DATA / "constituents.csv")["ticker"])
    chg["effective_date"] = pd.to_datetime(chg["effective_date"], errors="coerce")
    rem = chg[(chg["effective_date"] >= START) & chg["removed_ticker"].notna()]
    rem = rem.sort_values("effective_date").drop_duplicates("removed_ticker", keep="last")
    rem = rem[~rem["removed_ticker"].isin(cur)]
    meta = pd.DataFrame({"ticker": rem["removed_ticker"].str.strip().values,
                         "name": rem["removed_name"].values,
                         "removal_date": rem["effective_date"].dt.date.values})
    meta["yahoo_ticker"] = meta["ticker"].str.replace(".", "-", regex=False)
    print(f"removed since {START}: {len(meta)}")

    # prices (many delisted symbols return nothing)
    adj = fetch_all(meta["yahoo_ticker"].tolist(), auto_adjust=True)
    close = fetch_all(meta["yahoo_ticker"].tolist(), auto_adjust=False)
    adj.to_csv(DATA / "prices_removed_adjclose.csv.gz", float_format="%.4f")
    close.to_csv(DATA / "prices_removed_close.csv.gz", float_format="%.4f")
    rows = []
    for t in meta["yahoo_ticker"]:
        if t in adj.columns and adj[t].notna().any():
            try:
                for d, r in yf.Ticker(t).splits.items():
                    rows.append({"ticker": t, "date": pd.Timestamp(d).date(), "ratio": float(r)})
            except Exception:
                pass
    pd.DataFrame(rows, columns=["ticker", "date", "ratio"]).to_csv(DATA / "splits_removed.csv", index=False)
    meta["has_prices"] = meta["yahoo_ticker"].map(lambda t: bool(t in adj.columns and adj[t].notna().sum() > 60))

    # SEC: CIK from the ticker file, then SIC code and fundamentals
    s = requests.Session()
    s.headers.update({"User-Agent": SEC_UA})
    tick = s.get("https://www.sec.gov/files/company_tickers.json", timeout=60).json()
    cik_of = {v["ticker"].upper(): str(v["cik_str"]).zfill(10) for v in tick.values()}
    meta["cik"] = meta["ticker"].str.upper().map(cik_of)
    sic, sicd, frows = {}, {}, []
    for _, m in meta[meta["cik"].notna()].iterrows():
        try:
            sub = s.get(f"https://data.sec.gov/submissions/CIK{m['cik']}.json", timeout=60).json()
            sic[m["ticker"]], sicd[m["ticker"]] = sub.get("sic"), sub.get("sicDescription")
        except Exception:
            pass
        time.sleep(0.12)
        data = get_json(m["cik"], s)
        time.sleep(0.12)
        if not data:
            continue
        facts = data.get("facts", {})
        for concept, taxo in CONCEPTS.items():
            node = facts.get(taxo, {}).get(concept)
            if not node:
                continue
            for unit, items in node.get("units", {}).items():
                for it in items:
                    if it.get("form") in KEEP_FORMS:
                        frows.append({"ticker": m["ticker"], "cik": m["cik"], "concept": concept, "unit": unit,
                                      "value": it.get("val"), "start": it.get("start"), "end": it.get("end"),
                                      "fy": it.get("fy"), "fp": it.get("fp"), "form": it.get("form"),
                                      "filed": it.get("filed"), "frame": it.get("frame")})
    meta["sic"] = meta["ticker"].map(sic)
    meta["sic_description"] = meta["ticker"].map(sicd)
    fdf = pd.DataFrame(frows).drop_duplicates()
    fdf.to_csv(DATA / "fundamentals_removed_long.csv.gz", index=False)
    meta["has_fundamentals"] = meta["ticker"].isin(set(fdf["ticker"])) if len(fdf) else False
    meta.to_csv(DATA / "removed_metadata.csv", index=False)
    update_manifest("removed", {
        "since": START, "n_removed": int(len(meta)), "with_prices": int(meta["has_prices"].sum()),
        "with_cik": int(meta["cik"].notna().sum()), "with_fundamentals": int(meta["has_fundamentals"].sum()),
        "with_both": int((meta["has_prices"] & meta["has_fundamentals"]).sum()),
    })
    print(f"removed: {len(meta)} | prices {meta['has_prices'].sum()} | fundamentals {meta['has_fundamentals'].sum()}")


if __name__ == "__main__":
    main()
