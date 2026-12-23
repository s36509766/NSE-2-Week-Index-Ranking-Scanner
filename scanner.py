import os
import re
import json
import time
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import quote, urljoin
from io import StringIO

import requests
import pandas as pd
import yfinance as yf


# =========================================================
# CONFIGURATION
# =========================================================

TZ = ZoneInfo("Asia/Kolkata")
API_TOKEN = os.getenv("API_TOKEN", "").strip()
APPS_SCRIPT_URL = os.getenv("APPS_SCRIPT_WEB_APP_URL", "").strip()

MAPPING_URLS = [
    "https://iislliveblob.niftyindices.com/assets/json/IndexMapping.json",
    "https://liveindexsa.niftyindices.com/assets/json/IndexMapping.json",
]
HISTORY_URLS = [
    "https://www.niftyindices.com/Backpage.aspx/getHistoricaldatatabletoString",
    "https://www.niftyindices.com/BackPage/getHistoricaldatatabletoString",
]

TODAY = datetime.now(TZ).date()
START_DATE = TODAY - timedelta(days=365)
MIN_STOCK_PRICE = 10.0
MIN_STOCK_HISTORY = 201
TOP_INDEX_COUNT = 8
TOP_STOCKS_PER_INDEX = 8
REQUEST_TIMEOUT = 35

INDEXES = [
    "NIFTY IT",
    "NIFTY PRIVATE BANK",
    "NIFTY BANK",
    "NIFTY FMCG",
    "NIFTY SERVICES SECTOR",
    "NIFTY FINANCIAL SERVICES 25/50",
    "NIFTY NEXT 50",
    "NIFTY MNC",
    "NIFTY500 MULTIFACTOR MQVLV 50",
    "NIFTY MIDSMALLCAP400 MOMENTUM QUALITY 100",
    "NIFTY MIDSMALL HEALTHCARE",
    "NIFTY MIDCAP 100",
    "NIFTY INDIA SELECT 5 CORPORATE GROUPS (MAATR)",
    "NIFTY100 EQUAL WEIGHT",
    "NIFTY MIDCAP150 MOMENTUM 50",
    "NIFTY50 EQUAL WEIGHT",
    "NIFTY PHARMA",
    "NIFTY ALPHA 50",
    "NIFTY500 MOMENTUM 50",
    "NIFTY200 MOMENTUM 30",
    "NIFTY SMALLCAP250 MOMENTUM QUALITY 100",
    "NIFTY500 MULTICAP MOMENTUM QUALITY 50",
    "NIFTY ENERGY",
    "NIFTY FINANCIAL SERVICES EX-BANK",
    "NIFTY CONSUMER DURABLES",
]

# Direct official constituent CSV links.
CONSTITUENT_URLS = {
    "NIFTY IT": "https://www.niftyindices.com/IndexConstituent/ind_niftyitlist.csv",
    "NIFTY PRIVATE BANK": "https://www.niftyindices.com/IndexConstituent/ind_nifty_privatebanklist.csv",
    "NIFTY BANK": "https://www.niftyindices.com/IndexConstituent/ind_niftybanklist.csv",
    "NIFTY FMCG": "https://www.niftyindices.com/IndexConstituent/ind_niftyfmcglist.csv",
    "NIFTY SERVICES SECTOR": "https://www.niftyindices.com/IndexConstituent/ind_niftyservicelist.csv",
    "NIFTY NEXT 50": "https://nsearchives.nseindia.com/content/indices/ind_niftynext50list.csv",
    "NIFTY MNC": "https://www.niftyindices.com/IndexConstituent/ind_niftymnclist.csv",
    "NIFTY MIDCAP 100": "https://nsearchives.nseindia.com/content/indices/ind_niftymidcap100list.csv",
    "NIFTY PHARMA": "https://www.niftyindices.com/IndexConstituent/ind_niftypharmalist.csv",
    "NIFTY FINANCIAL SERVICES 25/50": "https://www.niftyindices.com/IndexConstituent/ind_niftyfinancelist.csv",
    "NIFTY ENERGY": "https://www.niftyindices.com/IndexConstituent/ind_niftyenergylist.csv",
    "NIFTY MIDSMALL HEALTHCARE": "https://www.niftyindices.com/IndexConstituent/ind_niftymidsmallhealthcare_list.csv",
    "NIFTY200 MOMENTUM 30": "https://www.niftyindices.com/IndexConstituent/ind_nifty200Momentum30_list.csv",
    # Equal Weight index uses NIFTY50 constituents.
    "NIFTY50 EQUAL WEIGHT": "https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv",
}

# Official index pages. The script accepts only CSV links actually found on these pages.
CONSTITUENT_PAGE_URLS = {
    "NIFTY500 MOMENTUM 50":
        "https://www.niftyindices.com/indices/equity/strategy-indices/nifty500-momentum-50",
    "NIFTY500 MULTICAP MOMENTUM QUALITY 50":
        "https://www.niftyindices.com/indices/equity/strategy-indices/nifty500-multicap-momentum-quality50",
    "NIFTY500 MULTIFACTOR MQVLV 50":
        "https://www.niftyindices.com/indices/equity/strategy-indices/nifty500-multifactor--mqvlv-50",
    "NIFTY MIDCAP150 MOMENTUM 50":
        "https://www.niftyindices.com/indices/equity/strategy-indices/nifty-midcap150-momentum-50",
}

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.niftyindices.com/",
})

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("NSE_2_Week_Index_Ranking")


# =========================================================
# COMMON HELPERS
# =========================================================

def normalize(value):
    return re.sub(r"\s+", " ", str(value or "").strip()).upper()


def tradingview_url(symbol):
    encoded = quote(str(symbol).strip().upper(), safe="")
    return f"https://in.tradingview.com/chart/?symbol=NSE%3A{encoded}"


def today_ist():
    return datetime.now(TZ).strftime("%d-%m-%Y %H:%M:%S")


def parse_json_response(response):
    response.raise_for_status()
    body = response.content.decode("utf-8-sig", errors="replace").strip()
    if not body:
        raise ValueError("Empty response received.")
    return json.loads(body)


# =========================================================
# OFFICIAL INDEX MAPPING
# =========================================================

def parse_mapping_records(data):
    if isinstance(data, str):
        data = json.loads(data)

    if isinstance(data, dict):
        for key in ("data", "d", "Data", "indices", "Indices"):
            if key in data:
                candidate = data[key]
                if isinstance(candidate, str):
                    try:
                        candidate = json.loads(candidate)
                    except Exception:
                        pass
                if isinstance(candidate, list):
                    data = candidate
                    break

    if not isinstance(data, list):
        raise ValueError("Official mapping response is not a list.")

    names = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        for key in (
            "Trading_Index_Name", "Index_long_name",
            "Index_Name", "indexName", "IndexName"
        ):
            if item.get(key):
                names.add(normalize(item[key]))
    return names


def get_official_index_names():
    last_error = None
    for url in MAPPING_URLS:
        for attempt in range(3):
            try:
                logger.info("Downloading official index mapping: %s", url)
                response = SESSION.get(url, timeout=REQUEST_TIMEOUT)
                names = parse_mapping_records(parse_json_response(response))
                if names:
                    logger.info("Official mapping loaded: %s index names", len(names))
                    return names
                raise ValueError("Mapping did not contain index names.")
            except Exception as error:
                last_error = error
                logger.warning("Mapping attempt %s failed: %s", attempt + 1, error)
                if attempt < 2:
                    time.sleep((5, 10)[attempt])
    raise RuntimeError(f"Could not load official index mapping: {last_error}")


# =========================================================
# OFFICIAL INDEX HISTORICAL DATA
# =========================================================

def get_index_history(index_name):
    cinfo = {
        "name": index_name,
        "startDate": START_DATE.strftime("%d-%b-%Y"),
        "endDate": TODAY.strftime("%d-%b-%Y"),
        "indexName": index_name,
    }
    cinfo_string = json.dumps(cinfo, separators=(",", ":"))
    bootstrap_url = "https://www.niftyindices.com/reports/historical-data"
    last_error = None

    for endpoint in HISTORY_URLS:
        try:
            SESSION.get(bootstrap_url, timeout=REQUEST_TIMEOUT)
            response = SESSION.post(
                endpoint,
                json={"cinfo": cinfo_string},
                headers={
                    "Content-Type": "application/json; charset=UTF-8",
                    "X-Requested-With": "XMLHttpRequest",
                },
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            raw = response.json()

            if isinstance(raw, dict):
                raw = raw.get("d", raw.get("data", raw))
            if isinstance(raw, str):
                raw = json.loads(raw)
            if not isinstance(raw, list) or not raw:
                raise ValueError("No historical records returned.")

            frame = pd.DataFrame(raw)
            frame.columns = [str(c).strip().upper() for c in frame.columns]

            date_col = next(
                (c for c in ("HISTORICALDATE", "DATE", "INDEX DATE") if c in frame.columns),
                None,
            )
            close_col = next(
                (c for c in ("CLOSE", "CLOSING", "CLOSE INDEX VALUE") if c in frame.columns),
                None,
            )
            if not date_col or not close_col:
                raise ValueError(f"Date/close columns missing: {list(frame.columns)}")

            result = frame[[date_col, close_col]].copy()
            result.columns = ["Date", "Close"]
            result["Date"] = pd.to_datetime(result["Date"], errors="coerce", dayfirst=True)
            result["Close"] = pd.to_numeric(
                result["Close"].astype(str).str.replace(",", "", regex=False),
                errors="coerce",
            )
            result = (
                result.dropna()
                .sort_values("Date")
                .drop_duplicates("Date", keep="last")
                .reset_index(drop=True)
            )
            if len(result) < 11:
                raise ValueError(f"Only {len(result)} trading sessions returned.")
            return result

        except Exception as error:
            last_error = error
            logger.warning("History request failed for %s: %s", index_name, error)

    raise RuntimeError(f"Historical data failed for {index_name}: {last_error}")


def build_index_ranking():
    official_names = get_official_index_names()
    missing = [name for name in INDEXES if normalize(name) not in official_names]
    if missing:
        raise RuntimeError(
            "Indices missing from official mapping: " + ", ".join(missing)
        )

    rows = []
    for index_name in INDEXES:
        logger.info("Getting history: %s", index_name)
        history = get_index_history(index_name)

        cmp_value = float(history["Close"].iloc[-1])
        old_close = float(history["Close"].iloc[-11])
        if old_close <= 0:
            raise ValueError(f"Invalid reference close for {index_name}")

        two_week_return = (cmp_value / old_close - 1.0) * 100.0
        rows.append({
            "Index Name": index_name,
            "CMP": round(cmp_value, 2),
            "Previous Close": round(old_close, 2),
            "2 Week Return %": round(two_week_return, 2),
            "Date": history["Date"].iloc[-1].strftime("%d-%m-%Y"),
            "Last Updated IST": today_ist(),
            "TradingView URL": tradingview_url(index_name.replace(" ", "")),
        })
        time.sleep(0.25)

    rows.sort(key=lambda item: item["2 Week Return %"], reverse=True)
    for rank, row in enumerate(rows, start=1):
        row["Rank"] = rank
    return rows


# =========================================================
# OFFICIAL CONSTITUENT LISTS
# =========================================================

def download_constituent_csv(url):
    response = SESSION.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    content = response.content.decode("utf-8-sig", errors="replace")
    if not content.strip():
        raise ValueError("Constituent CSV is empty.")

    frame = pd.read_csv(StringIO(content))
    frame.columns = [str(c).strip().upper() for c in frame.columns]
    symbol_col = next(
        (c for c in ("SYMBOL", "SECURITY", "TICKER") if c in frame.columns),
        None,
    )
    if not symbol_col:
        raise ValueError("CSV does not contain a SYMBOL column.")

    symbols = []
    for value in frame[symbol_col].dropna().astype(str):
        symbol = value.strip().upper()
        if re.fullmatch(r"[A-Z0-9&.-]+", symbol):
            symbols.append(symbol)

    symbols = sorted(set(symbols))
    if not symbols:
        raise ValueError("No valid symbols in constituent CSV.")
    return symbols


def get_official_csv_from_page(page_url):
    response = SESSION.get(page_url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    candidates = re.findall(
        r"""(?:href|data-url|data-href)\s*=\s*["']([^"']+\.csv(?:\?[^"']*)?)["']""",
        response.text,
        flags=re.IGNORECASE,
    )

    for candidate in candidates:
        csv_url = urljoin(page_url, candidate)
        host = re.sub(r"^https?://", "", csv_url).split("/")[0].lower()
        if not (host.endswith("niftyindices.com") or host.endswith("nseindia.com")):
            continue
        try:
            symbols = download_constituent_csv(csv_url)
            logger.info("Official CSV found: %s", csv_url)
            return symbols
        except Exception as error:
            logger.warning("Official CSV link rejected: %s", error)

    raise ValueError("No accessible official CSV link found on index page.")


def get_constituents(index_name):
    if index_name in CONSTITUENT_URLS:
        return download_constituent_csv(CONSTITUENT_URLS[index_name])

    page_url = CONSTITUENT_PAGE_URLS.get(index_name)
    if page_url:
        return get_official_csv_from_page(page_url)

    raise ValueError(f"No verified official constituent source for {index_name}")


# =========================================================
# STOCK PRICE AND EMA
# =========================================================

def extract_stock_close(downloaded, ticker):
    if downloaded is None or downloaded.empty:
        return pd.Series(dtype="float64")

    close_data = None
    if isinstance(downloaded.columns, pd.MultiIndex):
        for level in range(downloaded.columns.nlevels):
            if "Close" in downloaded.columns.get_level_values(level):
                close_data = downloaded.xs(
                    "Close", axis=1, level=level, drop_level=True
                )
                break
    elif "Close" in downloaded.columns:
        close_data = downloaded["Close"]

    if close_data is None:
        return pd.Series(dtype="float64")

    if isinstance(close_data, pd.DataFrame):
        if ticker in close_data.columns:
            close_data = close_data[ticker]
        elif close_data.shape[1] == 1:
            close_data = close_data.iloc[:, 0]
        else:
            return pd.Series(dtype="float64")

    return pd.to_numeric(close_data, errors="coerce").dropna()


def get_stock_history(symbol):
    ticker = f"{symbol}.NS"
    data = yf.download(
        tickers=ticker,
        period="1y",
        interval="1d",
        auto_adjust=True,
        group_by="column",
        threads=False,
        progress=False,
    )
    return extract_stock_close(data, ticker)


def build_top_stocks(index_rows):
    output_rows = []

    for index_row in index_rows[:TOP_INDEX_COUNT]:
        index_name = index_row["Index Name"]
        sector_rank = index_row["Rank"]

        try:
            symbols = get_constituents(index_name)
        except Exception as error:
            logger.error("Skipping %s; official constituents unavailable: %s", index_name, error)
            continue

        logger.info("%s: scanning %s constituents", index_name, len(symbols))
        candidates = []

        for count, symbol in enumerate(symbols, start=1):
            try:
                closes = get_stock_history(symbol)
                if len(closes) < MIN_STOCK_HISTORY:
                    continue

                cmp_value = float(closes.iloc[-1])
                previous_close = float(closes.iloc[-11])
                if cmp_value <= MIN_STOCK_PRICE or previous_close <= 0:
                    continue

                ema200 = float(closes.ewm(span=200, adjust=False).mean().iloc[-1])
                if ema200 <= 0:
                    continue

                two_week_return = (cmp_value / previous_close - 1.0) * 100.0
                cmp_to_ema = (cmp_value / ema200 - 1.0) * 100.0

                candidates.append({
                    "Sector Rank": sector_rank,
                    "Sector / Index Name": index_name,
                    "Date": datetime.now(TZ).strftime("%d-%m-%Y"),
                    "Symbol": symbol,
                    "CMP": round(cmp_value, 2),
                    "EMA 200": round(ema200, 2),
                    "CMP to EMA 200 %": round(cmp_to_ema, 2),
                    "2 Week Return %": round(two_week_return, 2),
                    "TradingView URL": tradingview_url(symbol),
                })

                if count % 25 == 0:
                    logger.info("%s checked %s/%s", index_name, count, len(symbols))

            except Exception as error:
                logger.debug("Skipping stock %s: %s", symbol, error)

            time.sleep(0.05)

        candidates.sort(key=lambda item: item["2 Week Return %"], reverse=True)
        for stock_rank, row in enumerate(candidates[:TOP_STOCKS_PER_INDEX], start=1):
            row["Stock Rank"] = stock_rank
            output_rows.append(row)

        logger.info("%s selected %s stocks", index_name, min(len(candidates), TOP_STOCKS_PER_INDEX))

    return output_rows


# =========================================================
# GOOGLE SHEETS UPDATE
# =========================================================

def update_google_sheet(index_rows, stock_rows):
    if not API_TOKEN:
        raise RuntimeError("GitHub secret API_TOKEN is missing.")
    if not APPS_SCRIPT_URL:
        raise RuntimeError("GitHub secret APPS_SCRIPT_WEB_APP_URL is missing.")

    payload = {
        "action": "update",
        "token": API_TOKEN,
        "indexRows": index_rows,
        "stockUpdate": stock_rows is not None,
    }
    # Omit stockRows when scan fails, preserving existing stock sheet.
    if stock_rows is not None:
        payload["stockRows"] = stock_rows

    logger.info("Uploading results to Google Sheets...")
    response = requests.post(
        APPS_SCRIPT_URL,
        json=payload,
        headers={"Content-Type": "application/json"},
        timeout=90,
    )
    response.raise_for_status()

    try:
        result = response.json()
    except Exception as error:
        raise RuntimeError(
            "Apps Script returned non-JSON response: " + response.text[:500]
        ) from error

    if not isinstance(result, dict) or not result.get("ok"):
        raise RuntimeError(f"Apps Script update failed: {result}")

    logger.info("Google Sheets update successful: %s", result)


# =========================================================
# MAIN
# =========================================================

def main():
    logger.info("NSE 2 Week Index Ranking Scanner Started")
    logger.info("IST time: %s", today_ist())

    index_rows = build_index_ranking()
    logger.info("Index ranking complete: %s indices", len(index_rows))

    stock_rows = None
    try:
        stock_rows = build_top_stocks(index_rows)
        if not stock_rows:
            logger.warning("No stock rows generated; preserving existing Top 8 Stocks sheet.")
            stock_rows = None
    except Exception:
        logger.exception("Stock scan failed; preserving existing Top 8 Stocks sheet.")
        stock_rows = None

    update_google_sheet(index_rows, stock_rows)
    logger.info("Scanner completed successfully.")


if __name__ == "__main__":
    main()
