"""Step 1 - Current S&P 500 constituents and historical index changes (Wikipedia).

Outputs
- data/constituents.csv          : ticker, yahoo_ticker, name, sector, sub_industry, cik, date_added
- data/constituent_changes.csv   : effective_date, added_ticker, added_name, removed_ticker, removed_name, reason
The changes table is used later to quantify survivorship bias in the backtest.
"""
from __future__ import annotations

from io import StringIO

import pandas as pd
import requests

from common import DATA, WEB_UA, update_manifest

URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"


def main() -> None:
    html = requests.get(URL, headers={"User-Agent": WEB_UA}, timeout=60).text
    tables = pd.read_html(StringIO(html))

    cons = tables[0].rename(columns={
        "Symbol": "ticker", "Security": "name", "GICS Sector": "sector",
        "GICS Sub-Industry": "sub_industry", "CIK": "cik", "Date added": "date_added",
    })
    cons = cons[["ticker", "name", "sector", "sub_industry", "cik", "date_added"]].copy()
    cons["ticker"] = cons["ticker"].str.strip()
    cons["yahoo_ticker"] = cons["ticker"].str.replace(".", "-", regex=False)  # BRK.B -> BRK-B
    cons["cik"] = cons["cik"].astype(int).astype(str).str.zfill(10)
    cons = cons.sort_values("ticker").reset_index(drop=True)

    if not 490 <= len(cons) <= 510:
        raise SystemExit(f"Unexpected constituent count: {len(cons)}")
    cons.to_csv(DATA / "constituents.csv", index=False)

    chg = tables[1].copy()
    chg.columns = ["_".join(dict.fromkeys(str(c) for c in col)) if isinstance(col, tuple) else str(col)
                   for col in chg.columns]
    rename = {}
    for c in chg.columns:
        lc = c.lower()
        if "date" in lc:
            rename[c] = "effective_date"
        elif lc.startswith("added") and "ticker" in lc:
            rename[c] = "added_ticker"
        elif lc.startswith("added"):
            rename[c] = "added_name"
        elif lc.startswith("removed") and "ticker" in lc:
            rename[c] = "removed_ticker"
        elif lc.startswith("removed"):
            rename[c] = "removed_name"
        elif "reason" in lc:
            rename[c] = "reason"
    chg = chg.rename(columns=rename)
    chg["effective_date"] = pd.to_datetime(chg["effective_date"], errors="coerce").dt.date
    chg.to_csv(DATA / "constituent_changes.csv", index=False)

    update_manifest("constituents", {
        "source": URL,
        "n_constituents": int(len(cons)),
        "n_sectors": int(cons["sector"].nunique()),
        "n_changes": int(len(chg)),
        "oldest_change": str(chg["effective_date"].min()),
    })
    print(f"constituents: {len(cons)} | changes: {len(chg)}")


if __name__ == "__main__":
    main()
