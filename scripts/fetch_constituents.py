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
CHANGES_URL = "https://en.wikipedia.org/wiki/Historical_components_of_the_S%26P_500"  # change log moved here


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

    # Historical changes: secondary table (survivorship analysis) - never blocks the pipeline.
    n_changes, oldest, chg_error = 0, None, None
    try:
        chg = None
        try:  # the change log is the table id="changes", now on its own Wikipedia page
            html_c = requests.get(CHANGES_URL, headers={"User-Agent": WEB_UA}, timeout=60).text
            chg = pd.read_html(StringIO(html_c), attrs={"id": "changes"})[0]
        except ValueError:
            for t in tables[1:]:
                flat = " ".join(" ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in t.columns).lower()
                if ("added" in flat or "addition" in flat) and ("removed" in flat or "removal" in flat):
                    chg = t.copy()
                    break
        print("tables found:", [list(map(str, t.columns))[:6] for t in tables[:4]])
        if chg is None:
            raise ValueError("changes table not found")
        print("changes table columns:", list(chg.columns))
        # Wikipedia layout: Date | Added ticker | Added security | Removed ticker | Removed security | Reason
        names = ["effective_date", "added_ticker", "added_name", "removed_ticker", "removed_name", "reason"]
        chg = chg.iloc[:, :len(names)].copy()
        chg.columns = names[:chg.shape[1]]
        chg["effective_date"] = pd.to_datetime(chg["effective_date"], errors="coerce", format="mixed").dt.date
        for c in ["added_ticker", "removed_ticker"]:
            chg[c] = chg[c].astype("string").str.strip().replace({"": pd.NA, "nan": pd.NA})
        chg.to_csv(DATA / "constituent_changes.csv", index=False)
        n_changes, oldest = int(len(chg)), str(chg["effective_date"].min())
    except Exception as exc:
        chg_error = repr(exc)
        print(f"WARNING changes table: {chg_error}")

    update_manifest("constituents", {
        "source": URL,
        "n_constituents": int(len(cons)),
        "n_sectors": int(cons["sector"].nunique()),
        "n_changes": n_changes,
        "oldest_change": oldest,
        "changes_error": chg_error,
    })
    print(f"constituents: {len(cons)} | changes: {n_changes}")


if __name__ == "__main__":
    main()
