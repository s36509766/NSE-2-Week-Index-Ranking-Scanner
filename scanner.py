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

=========================================================

CONFIGURATION

=========================================================

TZ = ZoneInfo("Asia/Kolkata")

API_TOKEN = os.getenv("API_TOKEN", "").strip()
APPS_SCRIPT_URL = os.getenv("APPS_SCRIPT_WEB_APP_URL", "").strip()

HISTORY_URLS = [
"https://www.niftyindices.com/Backpage.aspx/getHistoricaldatatabletoString",
"https://www.niftyindices.com/BackPage/getHistoricaldatatabletoString"
]

MAPPING_URL = (
"https://iislliveblob.niftyindices.com/"
"assets/json/IndexMapping.json"
)

MAPPING_FALLBACK_URL = (
"https://liveindexsa.niftyindices.com/"
"assets/json/IndexMapping.json"
)

MAPPING_MAX_ATTEMPTS = 3
MAPPING_RETRY_DELAYS = [5, 10]

TODAY = datetime.now(TZ).date()
START_DATE = TODAY - timedelta(days=365)

MIN_STOCK_PRICE = 10
MIN_STOCK_HISTORY = 201

TOP_INDEX_COUNT = 8
TOP_STOCKS_PER_INDEX = 8

=========================================================

LOGGING

=========================================================

logging.basicConfig(
level=logging.INFO,
format="%(asctime)s | %(levelname)s | %(message)s"
)

=========================================================

NIFTY INDICES

=========================================================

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
"NIFTY CONSUMER DURABLES"
]

=========================================================

OFFICIAL CONSTITUENT CSV URLS

=========================================================

CONSTITUENT_URLS = {

"NIFTY IT":
    "https://www.niftyindices.com/IndexConstituent/ind_niftyitlist.csv",

"NIFTY PRIVATE BANK":
    "https://www.niftyindices.com/IndexConstituent/ind_nifty_privatebanklist.csv",

"NIFTY BANK":
    "https://www.niftyindices.com/IndexConstituent/ind_niftybanklist.csv",

"NIFTY FMCG":
    "https://www.niftyindices.com/IndexConstituent/ind_niftyfmcglist.csv",

"NIFTY SERVICES SECTOR":
    "https://www.niftyindices.com/IndexConstituent/ind_niftyservicelist.csv",

"NIFTY NEXT 50":
    "https://nsearchives.nseindia.com/content/indices/ind_niftynext50list.csv",

"NIFTY MNC":
    "https://www.niftyindices.com/IndexConstituent/ind_niftymnclist.csv",

"NIFTY MIDCAP 100":
    "https://nsearchives.nseindia.com/content/indices/ind_niftymidcap100list.csv",

"NIFTY PHARMA":
    "https://www.niftyindices.com/IndexConstituent/ind_niftypharmalist.csv",

"NIFTY FINANCIAL SERVICES 25/50":
    "https://www.niftyindices.com/IndexConstituent/ind_niftyfinancelist.csv",

"NIFTY ENERGY":
    "https://www.niftyindices.com/IndexConstituent/ind_niftyenergylist.csv",

# NIFTY50 EQUAL WEIGHT has the same constituents
# as its official parent index, NIFTY 50.

"NIFTY50 EQUAL WEIGHT":
    "https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv"

}

=========================================================

OFFICIAL INDEX CONSTITUENT PAGES

=========================================================

These are official NSE Indices pages.

The scanner extracts the actual CSV download link

from each page instead of guessing its filename.

CONSTITUENT_PAGE_URLS = {

"NIFTY MIDSMALL HEALTHCARE":
    "https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-midsmallhealthcare",

"NIFTY500 MOMENTUM 50":
    "https://www.niftyindices.com/indices/equity/strategy-indices/nifty500-momentum-50",

"NIFTY500 MULTICAP MOMENTUM QUALITY 50":
    "https://www.niftyindices.com/indices/equity/strategy-indices/nifty500-multicap-momentum-quality50",

"NIFTY500 MULTIFACTOR MQVLV 50":
    "https://www.niftyindices.com/indices/equity/strategy-indices/nifty500-multifactor--mqvlv-50",

"NIFTY MIDCAP150 MOMENTUM 50":
    "https://www.niftyindices.com/indices/equity/strategy-indices/nifty-midcap150-momentum-50"

}

=========================================================

HTTP SESSION

=========================================================

SESSION = requests.Session()

SESSION.headers.update({

"User-Agent": (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
),

"Accept": (
    "application/json, text/javascript, "
    "text/html, */*; q=0.01"
),

"Content-Type": "application/json; charset=utf-8",

"Origin": "https://www.niftyindices.com",

"Referer": "https://www.niftyindices.com/",

"X-Requested-With": "XMLHttpRequest"

})

=========================================================

GENERAL HELPERS

=========================================================

def normalize(value):

return re.sub(
    r"\s+",
    " ",
    str(value).strip().upper()
)

def tradingview_url(symbol):

symbol = str(symbol).strip().upper()

encoded_symbol = quote(
    symbol,
    safe=""
)

return (
    "https://in.tradingview.com/chart/"
    "?symbol=NSE%3A"
    + encoded_symbol
)

def current_date_string():

return datetime.now(TZ).strftime("%d-%m-%Y")

=========================================================

OFFICIAL INDEX MAPPING

=========================================================

def parse_mapping_records(records):

if isinstance(records, dict):

    if "data" in records:
        records = records["data"]

    elif "d" in records:
        records = records["d"]

    else:
        records = list(records.values())

if isinstance(records, str):

    records = json.loads(records)

if isinstance(records, dict):

    records = list(records.values())

if not isinstance(records, list):

    raise ValueError(
        "Unexpected official mapping format"
    )

official_names = set()

for item in records:

    if not isinstance(item, dict):
        continue

    for key in [
        "Trading_Index_Name",
        "Index_long_name"
    ]:

        value = item.get(key)

        if value:

            official_names.add(
                normalize(value)
            )

if not official_names:

    raise ValueError(
        "No official index names found in mapping"
    )

return official_names

def get_official_index_names():

mapping_urls = [
    MAPPING_URL,
    MAPPING_FALLBACK_URL
]

last_error = None

for url in mapping_urls:

    logging.info(
        "Trying mapping source: %s",
        url
    )

    for attempt in range(
        1,
        MAPPING_MAX_ATTEMPTS + 1
    ):

        try:

            logging.info(
                "Mapping attempt %s/%s",
                attempt,
                MAPPING_MAX_ATTEMPTS
            )

            response = SESSION.get(
                url,
                timeout=(15, 30)
            )

            response.raise_for_status()

            records = json.loads(
                response.content.decode("utf-8-sig")
            )

            official_names = parse_mapping_records(
                records
            )

            logging.info(
                "Official mapping loaded: %s names",
                len(official_names)
            )

            logging.info(
                "Successful mapping source: %s",
                url
            )

            return official_names

        except Exception as error:

            last_error = error

            logging.error(
                "Mapping failed: %s",
                error
            )

            if attempt < MAPPING_MAX_ATTEMPTS:

                delay = MAPPING_RETRY_DELAYS[
                    attempt - 1
                ]

                logging.warning(
                    "Retrying after %s seconds",
                    delay
                )

                time.sleep(delay)

raise RuntimeError(
    "Both official mapping sources failed. "
    f"Last error: {last_error}"
)

=========================================================

HISTORICAL RESPONSE PARSER

=========================================================

def parse_history_response(response_data):

if isinstance(response_data, dict):

    if "d" in response_data:

        response_data = response_data["d"]

        if isinstance(response_data, str):

            response_data = json.loads(
                response_data
            )

elif isinstance(response_data, str):

    response_data = json.loads(
        response_data
    )

if not isinstance(response_data, list):

    raise ValueError(
        "Unexpected historical response format: "
        + str(response_data)[:500]
    )

return response_data

=========================================================

INDEX HISTORICAL DATA

=========================================================

def get_index_history(
index_name,
start_date,
end_date
):

start_text = start_date.strftime("%d-%b-%Y")
end_text = end_date.strftime("%d-%b-%Y")

cinfo = (
    "{'name':'" + index_name +
    "','startDate':'" + start_text +
    "','endDate':'" + end_text +
    "','indexName':'" + index_name + "'}"
)

payload = {
    "cinfo": cinfo
}

last_error = None

try:

    SESSION.get(
        "https://www.niftyindices.com/reports/historical-data",
        timeout=(5, 10)
    )

except Exception as error:

    logging.warning(
        "Historical page bootstrap warning: %s",
        error
    )

for url in HISTORY_URLS:

    try:

        logging.info(
            "Historical API request: %s",
            url
        )

        response = SESSION.post(
            url,
            json=payload,
            timeout=(20, 60)
        )

        response.raise_for_status()

        response_text = response.text.strip()

        if not response_text:

            raise ValueError(
                "Historical API returned an empty response"
            )

        if (
            response_text.startswith("<!DOCTYPE")
            or response_text.startswith("<html")
        ):

            raise ValueError(
                "Historical API returned HTML instead of JSON: "
                + response_text[:300]
            )

        response_data = response.json()

        records = parse_history_response(
            response_data
        )

        df = pd.DataFrame(records)

        if df.empty:

            raise ValueError(
                f"No historical data returned for {index_name}"
            )

        date_column = None
        close_column = None

        for column in df.columns:

            col = normalize(column)

            if col in [
                "HISTORICALDATE",
                "DATE"
            ]:

                date_column = column

            if col in [
                "CLOSE",
                "CLOSING"
            ]:

                close_column = column

        if date_column is None or close_column is None:

            raise ValueError(
                f"Required columns missing for {index_name}. "
                f"Available columns: {list(df.columns)}"
            )

        df["Date"] = pd.to_datetime(
            df[date_column],
            errors="coerce"
        )

        df["Close"] = pd.to_numeric(
            df[close_column].astype(str).str.replace(
                ",",
                "",
                regex=False
            ),
            errors="coerce"
        )

        df = df[
            ["Date", "Close"]
        ].dropna()

        df = df.sort_values("Date")

        df = df.drop_duplicates(
            subset=["Date"],
            keep="last"
        )

        df = df.reset_index(drop=True)

        if len(df) < 11:

            raise ValueError(
                f"Insufficient history for {index_name}: "
                f"{len(df)} records"
            )

        logging.info(
            "%s: downloaded %s historical records",
            index_name,
            len(df)
        )

        return df

    except Exception as error:

        last_error = error

        logging.error(
            "Historical source failed for %s: %s",
            index_name,
            error
        )

raise RuntimeError(
    f"All historical API URLs failed for {index_name}. "
    f"Last error: {last_error}"
)

=========================================================

INDEX RANKING

=========================================================

def build_index_ranking():

logging.info(
    "Downloading official index mapping"
)

official_names = get_official_index_names()

missing_indexes = []

for index_name in INDEXES:

    if normalize(index_name) not in official_names:

        missing_indexes.append(index_name)

if missing_indexes:

    raise RuntimeError(
        "Official mapping missing these indexes: "
        + ", ".join(missing_indexes)
    )

logging.info(
    "Official mapping verification successful"
)

results = []

for index_name in INDEXES:

    logging.info(
        "Downloading history: %s",
        index_name
    )

    df = get_index_history(
        index_name,
        START_DATE,
        TODAY
    )

    latest_close = float(
        df.iloc[-1]["Close"]
    )

    previous_close = float(
        df.iloc[-11]["Close"]
    )

    if previous_close <= 0:

        raise ValueError(
            f"Invalid previous close: {index_name}"
        )

    return_2week = (
        (latest_close / previous_close) - 1
    ) * 100

    results.append({

        "Index Name": index_name,

        "CMP": round(latest_close, 2),

        "Previous Close": round(previous_close, 2),

        "2 Week Return %": round(return_2week, 2),

        "Date": current_date_string(),

        "Last Updated IST": current_date_string(),

        "TradingView URL": tradingview_url(index_name)

    })

    time.sleep(0.3)

ranking = pd.DataFrame(results)

ranking = ranking.sort_values(
    "2 Week Return %",
    ascending=False
)

ranking = ranking.reset_index(drop=True)

ranking.insert(
    0,
    "Rank",
    range(1, len(ranking) + 1)
)

logging.info(
    "Index ranking completed: %s indexes",
    len(ranking)
)

return ranking.to_dict(
    orient="records"
)

=========================================================

EXTRACT OFFICIAL CSV LINK FROM OFFICIAL INDEX PAGE

=========================================================

def get_official_csv_from_page(index_name):

page_url = CONSTITUENT_PAGE_URLS.get(
    index_name
)

if not page_url:

    raise ValueError(
        "No official constituent page configured for "
        + index_name
    )

logging.info(
    "Opening official constituent page: %s",
    page_url
)

response = SESSION.get(
    page_url,
    timeout=(20, 60)
)

response.raise_for_status()

html = response.text

if not html or len(html) < 1000:

    raise ValueError(
        "Official index page returned incomplete HTML"
    )

# Extract CSV links from the official page.
# Do not construct or guess CSV filenames.

matches = re.findall(
    r"""(?:href|data-url|data-href)\s*=\s*["']([^"']+\.csv(?:\?[^"']*)?)["']""",
    html,
    flags=re.IGNORECASE
)

csv_urls = []

for link in matches:

    full_url = urljoin(
        page_url,
        link
    )

    if not full_url.lower().startswith(
        "https://www.niftyindices.com/"
    ):

        continue

    if "/indexconstituent/" not in full_url.lower():

        continue

    if full_url not in csv_urls:

        csv_urls.append(full_url)

if not csv_urls:

    raise ValueError(
        "No official IndexConstituent CSV link found "
        "in the official page HTML"
    )

if len(csv_urls) > 1:

    logging.warning(
        "%s: multiple official CSV links found; "
        "trying them one by one",
        index_name
    )

last_error = None

for csv_url in csv_urls:

    try:

        logging.info(
            "%s: official CSV link: %s",
            index_name,
            csv_url
        )

        symbols = download_constituent_csv(
            csv_url,
            index_name
        )

        if symbols:

            return symbols

    except Exception as error:

        last_error = error

        logging.warning(
            "Official CSV candidate failed: %s",
            error
        )

raise RuntimeError(
    "All official CSV links failed for "
    f"{index_name}. Last error: {last_error}"
)

=========================================================

DOWNLOAD AND VALIDATE CONSTITUENT CSV

=========================================================

def download_constituent_csv(
url,
index_name
):

response = SESSION.get(
    url,
    timeout=(20, 60)
)

response.raise_for_status()

content = response.content.decode(
    "utf-8-sig",
    errors="replace"
)

if not content.strip():

    raise ValueError(
        "Empty constituent CSV"
    )

df = pd.read_csv(
    StringIO(content)
)

if df.empty:

    raise ValueError(
        "Constituent CSV contains no rows"
    )

symbol_column = None

for column in df.columns:

    if normalize(column) == "SYMBOL":

        symbol_column = column
        break

if symbol_column is None:

    raise ValueError(
        "SYMBOL column missing. "
        f"Columns received: {list(df.columns)}"
    )

symbols = []

for value in df[symbol_column].dropna():

    symbol = normalize(value)

    if re.fullmatch(
        r"[A-Z0-9&.-]+",
        symbol
    ):

        symbols.append(symbol)

symbols = sorted(
    set(symbols)
)

if not symbols:

    raise ValueError(
        "No valid symbols found in constituent CSV"
    )

logging.info(
    "%s: official constituent CSV validated: %s symbols",
    index_name,
    len(symbols)
)

return symbols

=========================================================

INDEX CONSTITUENTS

=========================================================

def get_constituents(index_name):

# First use an existing official direct CSV URL.

if index_name in CONSTITUENT_URLS:

    url = CONSTITUENT_URLS[index_name]

    logging.info(
        "Downloading official constituents: %s",
        index_name
    )

    return download_constituent_csv(
        url,
        index_name
    )

# Otherwise extract the actual CSV link
# from the official NSE Indices page.

if index_name in CONSTITUENT_PAGE_URLS:

    return get_official_csv_from_page(
        index_name
    )

raise ValueError(
    "No verified official constituent source configured "
    f"for {index_name}"
)

=========================================================

YFINANCE DATA EXTRACTION

=========================================================

def extract_stock_close(
data,
ticker
):

if data is None or data.empty:

    return None

close_data = None

if isinstance(
    data.columns,
    pd.MultiIndex
):

    level0 = data.columns.get_level_values(0)
    level1 = data.columns.get_level_values(1)

    if ticker in level0:

        close_data = data[ticker]["Close"]

    elif ticker in level1:

        close_data = data.xs(
            ticker,
            axis=1,
            level=1
        )["Close"]

else:

    if "Close" in data.columns:

        close_data = data["Close"]

if close_data is None:

    return None

if isinstance(
    close_data,
    pd.DataFrame
):

    close_data = close_data.iloc[:, 0]

close_data = pd.to_numeric(
    close_data,
    errors="coerce"
).dropna()

if close_data.empty:

    return None

return close_data

=========================================================

TOP STOCKS FROM TOP 8 INDEXES

=========================================================

def build_top_stocks(index_rows):

stock_results = []

top_indexes = index_rows[:TOP_INDEX_COUNT]

for index_row in top_indexes:

    index_name = index_row["Index Name"]
    index_rank = index_row["Rank"]

    logging.info(
        "Scanning stocks for Rank %s: %s",
        index_rank,
        index_name
    )

    try:

        symbols = get_constituents(
            index_name
        )

    except Exception as error:

        logging.error(
            "Skipping %s: official constituents unavailable: %s",
            index_name,
            error
        )

        continue

    try:

        tickers = [
            symbol + ".NS"
            for symbol in symbols
        ]

        logging.info(
            "%s: downloading %s stock histories",
            index_name,
            len(tickers)
        )

        data = yf.download(
            tickers=tickers,
            period="1y",
            interval="1d",
            auto_adjust=True,
            group_by="ticker",
            threads=True,
            progress=False
        )

        if data is None or data.empty:

            logging.warning(
                "No stock data returned for %s",
                index_name
            )

            continue

    except Exception as error:

        logging.error(
            "Stock download failed for %s: %s",
            index_name,
            error
        )

        continue

    index_stock_results = []

    for symbol, ticker in zip(
        symbols,
        tickers
    ):

        try:

            close = extract_stock_close(
                data,
                ticker
            )

            if close is None:
                continue

            if len(close) < MIN_STOCK_HISTORY:
                continue

            cmp_price = float(
                close.iloc[-1]
            )

            if cmp_price <= MIN_STOCK_PRICE:
                continue

            previous_close = float(
                close.iloc[-11]
            )

            if previous_close <= 0:
                continue

            ema200 = float(
                close.ewm(
                    span=200,
                    adjust=False
                ).mean().iloc[-1]
            )

            return_2week = (
                (cmp_price / previous_close) - 1
            ) * 100

            cmp_to_ema = (
                (cmp_price / ema200) - 1
            ) * 100

            index_stock_results.append({

                "Sector Rank": index_rank,

                "Sector / Index Name": index_name,

                "Date": current_date_string(),

                "Symbol": symbol,

                "CMP": round(cmp_price, 2),

                "EMA 200": round(ema200, 2),

                "CMP to EMA 200 %": round(cmp_to_ema, 2),

                "2 Week Return %": round(return_2week, 2),

                "TradingView URL": tradingview_url(symbol)

            })

        except Exception as error:

            logging.warning(
                "Stock skipped %s: %s",
                symbol,
                error
            )

    index_stock_results.sort(
        key=lambda x: x["2 Week Return %"],
        reverse=True
    )

    top_stocks = index_stock_results[
        :TOP_STOCKS_PER_INDEX
    ]

    for rank, stock in enumerate(
        top_stocks,
        start=1
    ):

        stock["Stock Rank"] = rank

        stock_results.append(stock)

    logging.info(
        "%s: selected %s stocks",
        index_name,
        len(top_stocks)
    )

    time.sleep(0.5)

logging.info(
    "Total selected stocks: %s",
    len(stock_results)
)

return stock_results

=========================================================

GOOGLE SHEETS UPDATE

=========================================================

def update_google_sheet(
index_rows,
stock_rows=None
):

if not API_TOKEN:

    raise RuntimeError(
        "Missing GitHub Secret: API_TOKEN"
    )

if not APPS_SCRIPT_URL:

    raise RuntimeError(
        "Missing GitHub Secret: APPS_SCRIPT_WEB_APP_URL"
    )

payload = {

    "action": "update",

    "token": API_TOKEN,

    "indexRows": index_rows,

    "stockUpdate": stock_rows is not None

}

if stock_rows is not None:

    payload["stockRows"] = stock_rows

logging.info(
    "Sending data to Google Sheets"
)

response = requests.post(
    APPS_SCRIPT_URL,
    json=payload,
    timeout=(20, 120)
)

response.raise_for_status()

try:

    result = response.json()

except Exception:

    raise RuntimeError(
        "Apps Script returned invalid JSON: "
        + response.text[:500]
    )

if not result.get("ok", False):

    raise RuntimeError(
        "Google Sheets update failed: "
        + str(result)
    )

logging.info(
    "Google Sheets updated successfully"
)

logging.info(
    "Index rows updated: %s",
    result.get("indexRows")
)

logging.info(
    "Stock sheet updated: %s",
    result.get("stockUpdated")
)

return result

=========================================================

MAIN

=========================================================

def main():

logging.info(
    "NSE 2 Week Index Ranking Scanner Started"
)

logging.info(
    "Date: %s",
    current_date_string()
)

# STEP 1: INDEX RANKING

index_rows = build_index_ranking()

# STEP 2: STOCK SCAN

stock_rows = None

try:

    stock_rows = build_top_stocks(
        index_rows
    )

    if not stock_rows:

        raise ValueError(
            "No stock rows generated"
        )

except Exception as error:

    logging.error(
        "Stock scan failed: %s",
        error
    )

    logging.warning(
        "Existing stock sheet data will be preserved"
    )

    stock_rows = None

# STEP 3: GOOGLE SHEETS UPDATE

update_google_sheet(
    index_rows,
    stock_rows
)

logging.info(
    "NSE 2 Week Index Ranking Scanner Completed"
)

=========================================================

ENTRY POINT

=========================================================

if name == "main":

main()
