"""Step 4 - FRED history (public fredgraph CSV endpoint, no API key).

Outputs
- data/fred_daily.csv   : date, T10Y3M, BAA10Y, SP500   (daily, since 2010)
- data/fred_monthly.csv : date, SAHMREALTIME            (monthly, since 2010)
The Claude plugin cross-checks the most recent values against the FRED MCP connector.
"""
from __future__ import annotations

from io import StringIO

import os
import time

import pandas as pd
import requests

from common import DATA, WEB_UA, update_manifest

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=2010-01-01"
API = ("https://api.stlouisfed.org/fred/series/observations?series_id={sid}&api_key={key}"
       "&file_type=json&observation_start=2010-01-01")
API_KEY = os.environ.get("FRED_API_KEY", "")  # GitHub secret, never stored in the code
DAILY = ["T10Y3M", "BAA10Y", "SP500"]
MONTHLY = ["SAHMREALTIME"]


BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/124.0 Safari/537.36")


def fetch_api(sid: str) -> pd.Series:
    r = requests.get(API.format(sid=sid, key=API_KEY), timeout=(15, 120))
    r.raise_for_status()
    obs = r.json()["observations"]
    s = pd.Series({pd.Timestamp(o["date"]): pd.to_numeric(o["value"], errors="coerce") for o in obs}, name=sid)
    return s.dropna()


def fetch(sid: str) -> pd.Series:
    if API_KEY:
        return fetch_api(sid)
    last = None
    for attempt in range(3):
        try:
            r = requests.get(URL.format(sid=sid), headers={"User-Agent": BROWSER_UA, "Accept": "text/csv"},
                             timeout=(15, 120))
            r.raise_for_status()
            break
        except requests.RequestException as exc:  # FRED sometimes throttles cloud runners
            last = exc
            print(f"{sid} attempt {attempt + 1} failed: {exc}")
            time.sleep(20 * (attempt + 1))
    else:
        raise last
    df = pd.read_csv(StringIO(r.text))
    date_col = df.columns[0]
    s = pd.to_numeric(df[sid], errors="coerce")  # FRED uses "." or "" for missing days
    s.index = pd.to_datetime(df[date_col])
    return s.dropna().rename(sid)


def main() -> None:
    daily = pd.concat([fetch(s) for s in DAILY], axis=1).sort_index()
    monthly = pd.concat([fetch(s) for s in MONTHLY], axis=1).sort_index()
    daily.index.name = monthly.index.name = "date"
    daily.to_csv(DATA / "fred_daily.csv", float_format="%.4f")
    monthly.to_csv(DATA / "fred_monthly.csv", float_format="%.4f")
    update_manifest("fred", {
        "source": "FRED API" if API_KEY else "https://fred.stlouisfed.org (fredgraph CSV)",
        "last_obs": {c: str(daily[c].dropna().index.max().date()) for c in DAILY}
                    | {c: str(monthly[c].dropna().index.max().date()) for c in MONTHLY},
        "n_daily": int(len(daily)), "n_monthly": int(len(monthly)),
    })
    print(f"fred daily {daily.shape} monthly {monthly.shape}")


if __name__ == "__main__":
    main()
