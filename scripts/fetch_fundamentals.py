"""Step 3 - Point-in-time fundamentals from SEC EDGAR XBRL "companyfacts" (free, official).

For each constituent CIK we keep a short list of robust accounting concepts with, for every
reported value, its period (start/end), fiscal tags, form type and the FILING DATE.
The filing date is what makes the backtest point-in-time: a figure is only usable after `filed`.

Output
- data/fundamentals_long.csv.gz : ticker, cik, concept, unit, value, start, end, fy, fp, form, filed, frame
"""
from __future__ import annotations

import time

import pandas as pd
import requests

from common import DATA, SEC_UA, update_manifest

URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

# concept -> taxonomy. Several aliases per economic item; the scoring code picks the first available.
CONCEPTS = {
    # income statement
    "Revenues": "us-gaap",
    "RevenueFromContractWithCustomerExcludingAssessedTax": "us-gaap",
    "RevenueFromContractWithCustomerIncludingAssessedTax": "us-gaap",
    "SalesRevenueNet": "us-gaap",
    "RevenuesNetOfInterestExpense": "us-gaap",
    "CostOfRevenue": "us-gaap",
    "CostOfGoodsAndServicesSold": "us-gaap",
    "GrossProfit": "us-gaap",
    "OperatingIncomeLoss": "us-gaap",
    "NetIncomeLoss": "us-gaap",
    "ProfitLoss": "us-gaap",
    "NetIncomeLossAvailableToCommonStockholdersBasic": "us-gaap",  # BKNG tags 10-K/10-Q net income this way
    # balance sheet
    "Assets": "us-gaap",
    "Liabilities": "us-gaap",
    "StockholdersEquity": "us-gaap",
    "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest": "us-gaap",
    "LongTermDebt": "us-gaap",
    "LongTermDebtNoncurrent": "us-gaap",
    "LongTermDebtCurrent": "us-gaap",
    "DebtCurrent": "us-gaap",
    "CashAndCashEquivalentsAtCarryingValue": "us-gaap",
    # cash flow
    "NetCashProvidedByUsedInOperatingActivities": "us-gaap",
    "PaymentsToAcquirePropertyPlantAndEquipment": "us-gaap",
    # shares
    "EntityCommonStockSharesOutstanding": "dei",
    "CommonStockSharesOutstanding": "us-gaap",
    "WeightedAverageNumberOfDilutedSharesOutstanding": "us-gaap",
}
KEEP_FORMS = {"10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "20-F", "40-F"}

# Companies that moved to a new SEC registrant (holding-company reorganization, re-domiciliation):
# the history stays under the old CIK, so both are fetched and stored under the current ticker.
# Facts reported under both CIKs are kept; the plugin keeps the first-reported value per period.
PREDECESSOR_CIKS = {
    "XOM": ["0000034088"],  # Exxon Mobil Corp; new registrant CIK 2115436 from the Q2 2026 10-Q
}
SHORT_HISTORY_YEARS = 3  # flag tickers whose first filing is this recent (possible CIK change)


def get_json(cik: str, session: requests.Session) -> dict | None:
    for attempt in range(4):
        r = session.get(URL.format(cik=cik), timeout=60)
        if r.status_code == 200:
            return r.json()
        if r.status_code == 404:
            return None
        time.sleep(2 * (attempt + 1))  # 429 / 5xx back-off
    return None


def main() -> None:
    cons = pd.read_csv(DATA / "constituents.csv", dtype={"cik": str})
    session = requests.Session()
    session.headers.update({"User-Agent": SEC_UA, "Accept-Encoding": "gzip, deflate"})

    rows, failed = [], []
    for _, c in cons.iterrows():
        current = c["cik"].zfill(10)
        for cik in [current] + PREDECESSOR_CIKS.get(c["ticker"], []):
            data = get_json(cik, session)
            time.sleep(0.15)  # SEC fair-access limit is 10 requests/second
            if not data:
                if cik == current:
                    failed.append(c["ticker"])
                continue
            facts = data.get("facts", {})
            for concept, taxo in CONCEPTS.items():
                node = facts.get(taxo, {}).get(concept)
                if not node:
                    continue
                for unit, items in node.get("units", {}).items():
                    for it in items:
                        if it.get("form") not in KEEP_FORMS:
                            continue
                        rows.append({
                            "ticker": c["ticker"], "cik": cik, "concept": concept, "unit": unit,
                            "value": it.get("val"), "start": it.get("start"), "end": it.get("end"),
                            "fy": it.get("fy"), "fp": it.get("fp"), "form": it.get("form"),
                            "filed": it.get("filed"), "frame": it.get("frame"),
                        })

    df = pd.DataFrame(rows).drop_duplicates()
    df.to_csv(DATA / "fundamentals_long.csv.gz", index=False)

    coverage = df.groupby("concept")["ticker"].nunique().sort_values(ascending=False)
    first_filed = pd.to_datetime(df.groupby("ticker")["filed"].min())
    cutoff = pd.Timestamp.now() - pd.DateOffset(years=SHORT_HISTORY_YEARS)
    short_history = sorted(first_filed[first_filed > cutoff].index)
    update_manifest("fundamentals", {
        "source": "SEC EDGAR XBRL companyfacts API",
        "n_rows": int(len(df)),
        "n_tickers_ok": int(df["ticker"].nunique()),
        "failed_tickers": failed,
        "earliest_filed": str(df["filed"].min()),
        "latest_filed": str(df["filed"].max()),
        "coverage_by_concept": {k: int(v) for k, v in coverage.items()},
        "predecessor_ciks": PREDECESSOR_CIKS,
        "short_history_tickers": short_history,  # recent first filing: new listing or a CIK change to map
    })
    print(f"fundamentals: {len(df)} rows | {df['ticker'].nunique()} tickers | failed: {failed} | "
          f"short history (<{SHORT_HISTORY_YEARS}y): {short_history}")


if __name__ == "__main__":
    main()
