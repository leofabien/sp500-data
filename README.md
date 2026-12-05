# sp500-data

Data pipeline for **Team 3 – Intro to Fintech and Analytical Finance (John Carroll University)**,
Presentation 2 "Building an AI Finance Tool": *Which S&P 500 stocks will outperform and underperform SPY next year?*

A GitHub Actions workflow (`.github/workflows/refresh-data.yml`) runs every weekday after the US close
(and on demand) and writes the files below to `data/`. The Claude plugin downloads them from this repo.

| File | Source | Content |
|---|---|---|
| `constituents.csv` | Wikipedia | Current S&P 500 members, GICS sector, CIK |
| `constituent_changes.csv` | Wikipedia | Historical additions/removals (survivorship-bias analysis) |
| `prices_adjclose.csv.gz` | Yahoo Finance (yfinance) | Daily close adjusted for splits and dividends (total return), constituents + SPY + RSP |
| `prices_close.csv.gz` | Yahoo Finance (yfinance) | Daily close adjusted for splits only |
| `splits.csv` | Yahoo Finance (yfinance) | Split events (to rebuild raw prices for point-in-time market cap) |
| `fundamentals_long.csv.gz` | SEC EDGAR XBRL companyfacts | Accounting facts with period and **filing date** (point-in-time) |
| `fred_daily.csv` | FRED (public CSV) | T10Y3M, BAA10Y, SP500 daily since 2010 (cross-checked live by the FRED MCP connector) |
| `fred_monthly.csv` | FRED (public CSV) | SAHMREALTIME monthly since 2010 |
| `manifest.json` | pipeline | Timestamps, coverage, failed tickers (read by the verification step) |

No API key is used. SEC requests carry a descriptive User-Agent (repo variable `SEC_USER_AGENT`).

**Limitations:** yfinance is an unofficial Yahoo Finance interface (educational use); the constituent
list is today's list (survivorship bias, quantified with `constituent_changes.csv`).

Not investment advice.
