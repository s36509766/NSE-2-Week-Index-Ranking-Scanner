import os
import re
import json
import time
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from io import StringIO
from urllib.parse import quote

import requests
import pandas as pd
import yfinance as yf


# =====================================================
# CONFIGURATION
# =====================================================

TZ = ZoneInfo("Asia/Kolkata")

API_TOKEN = os.getenv("API_TOKEN", "").strip()
APPS_SCRIPT_URL = os.getenv("APPS_SCRIPT_WEB_APP_URL", "").strip()

HISTORY_URL = (
    "https://www.niftyindices.com/"
    "Backpage.aspx/getHistoricaldatatabletoString"
)

# ORIGINAL MAPPING URL - DO NOT CHANGE

MAPPING_URL = (
    "https://iislliveblob.niftyindices.com/"
    "assets/json/IndexMapping.json"
)

MAPPING_MAX_ATTEMPTS = 3
MAPPING_RETRY_DELAYS = [5, 10]


# =====================================================
# COLOR LOGGING STYLE
# =====================================================

class ColoredFormatter(logging.Formatter):

    RESET = "\033[0m"

    COLORS = {
        "DEBUG": "\033[36m",
        "INFO": "\033[32m",
        "WARNING": "\033[33m",
        "ERROR": "\033[31m",
        "CRITICAL": "\033[1;31m"
    }

    def format(self, record):

        color = self.COLORS.get(
            record.levelname,
            self.RESET
        )

        message = super().format(record)

        return f"{color}{message}{self.RESET}"


handler = logging.StreamHandler()

handler.setFormatter(
    ColoredFormatter(
        "%(asctime)s | %(levelname)s | %(message)s"
    )
)

logger = logging.getLogger()
logger.handlers.clear()
logger.addHandler(handler)
logger.setLevel(logging.INFO)


# =====================================================
# INDEX LIST
# =====================================================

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


# =====================================================
# OFFICIAL CONSTITUENT CSV SOURCES
# =====================================================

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

    "NIFTY MIDSMALL HEALTHCARE":
    "https://www.niftyindices.com/IndexConstituent/ind_niftymidsmallhealthcare_list.csv",

    "NIFTY SMALLCAP250 MOMENTUM QUALITY 100":
    "https://www.niftyindices.com/IndexConstituent/ind_niftySmallcap250MomentumQuality100_list.csv",

    "NIFTY FINANCIAL SERVICES 25/50":
    "https://www.niftyindices.com/IndexConstituent/ind_niftyfinancelist.csv",

    "NIFTY ENERGY":
    "https://www.niftyindices.com/IndexConstituent/ind_niftyenergylist.csv"

}


# =====================================================
# SESSION
# =====================================================

SESSION = requests.Session()

SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 Chrome/131.0 Safari/537.36",
    "Accept": "application/json, text/javascript, */*",
    "Content-Type": "application/json; charset=UTF-8",
    "Origin": "https://www.niftyindices.com",
    "Referer": "https://www.niftyindices.com/reports/historical-data",
    "X-Requested-With": "XMLHttpRequest"
})


# =====================================================
# HELPERS
# =====================================================

def normalize(value):

    return re.sub(
        r"\s+",
        " ",
        str(value or "").strip()
    ).upper()


def tradingview_url(symbol):

    return (
        "https://in.tradingview.com/chart/?symbol="
        + quote("NSE:" + symbol, safe="")
    )


# =====================================================
# OFFICIAL INDEX NAME VALIDATION
# =====================================================

def get_official_index_names():

    logging.info(
        "Downloading official index mapping: %s",
        MAPPING_URL
    )

    last_error = None

    for attempt in range(1, MAPPING_MAX_ATTEMPTS + 1):

        try:

            logging.info(
                "Mapping download attempt %s/%s",
                attempt,
                MAPPING_MAX_ATTEMPTS
            )

            response = SESSION.get(
                MAPPING_URL,
                timeout=(15, 30)
            )

            response.raise_for_status()

            records = response.json()

            if isinstance(records, dict):

                records = records.get(
                    "data",
                    records.get("d", [])
                )

                if isinstance(records, str):
                    records = json.loads(records)

            if not isinstance(records, list):

                raise RuntimeError(
                    "Unexpected official index mapping format"
                )

            official_names = set()

            for row in records:

                if not isinstance(row, dict):
                    continue

                for field in (
                    "Trading_Index_Name",
                    "Index_long_name"
                ):

                    value = row.get(field)

                    if value:
                        official_names.add(normalize(value))

            if not official_names:

                raise RuntimeError(
                    "Official index mapping returned no names"
                )

            logging.info(
                "Official index names loaded: %s",
                len(official_names)
            )

            return official_names

        except requests.exceptions.HTTPError as error:

            last_error = error

            status_code = (
                error.response.status_code
                if error.response is not None
                else None
            )

            logging.error(
                "Mapping HTTP error on attempt %s: %s",
                attempt,
                error
            )

            if status_code is not None and status_code < 500:
                break

        except (
            requests.exceptions.ConnectionError,
            requests.exceptions.Timeout
        ) as error:

            last_error = error

            logging.error(
                "Mapping connection/DNS error on attempt %s/%s: %s",
                attempt,
                MAPPING_MAX_ATTEMPTS,
                error
            )

        except (
            ValueError,
            RuntimeError,
            requests.exceptions.RequestException
        ) as error:

            last_error = error

            logging.error(
                "Mapping error on attempt %s/%s: %s",
                attempt,
                MAPPING_MAX_ATTEMPTS,
                error
            )

            break

        if attempt < MAPPING_MAX_ATTEMPTS:

            delay = MAPPING_RETRY_DELAYS[attempt - 1]

            logging.warning(
                "Mapping retrying after %s seconds",
                delay
            )

            time.sleep(delay)

    raise RuntimeError(
        "Official index mapping download failed after "
        f"{MAPPING_MAX_ATTEMPTS} attempts. "
        f"Original URL: {MAPPING_URL}. "
        f"Last error: {last_error}"
    )


# =====================================================
# INDEX HISTORY
# =====================================================

def parse_history_response(response_data):

    if isinstance(response_data, dict):

        if "d" in response_data:

            response_data = response_data["d"]

            if isinstance(response_data, str):
                response_data = json.loads(response_data)

    if not isinstance(response_data, list):

        raise RuntimeError(
            "Unexpected NSE index history response"
        )

    return response_data


def get_index_history(index_name, start_date, end_date):

    inner_data = {
        "name": index_name,
        "startDate": start_date.strftime("%d-%b-%Y"),
        "endDate": end_date.strftime("%d-%b-%Y"),
        "indexName": index_name
    }

    payload = {
        "cinfo": str(inner_data)
    }

    response = SESSION.post(
        HISTORY_URL,
        json=payload,
        timeout=40
    )

    response.raise_for_status()

    records = parse_history_response(
        response.json()
    )

    if not records:

        raise RuntimeError(
            f"No history available: {index_name}"
        )

    df = pd.DataFrame(records)

    date_column = next(
        (
            col for col in df.columns
            if normalize(col) in (
                "HISTORICALDATE",
                "DATE"
            )
        ),
        None
    )

    close_column = next(
        (
            col for col in df.columns
            if normalize(col) in (
                "CLOSE",
                "CLOSING"
            )
        ),
        None
    )

    if date_column is None or close_column is None:

        raise RuntimeError(
            f"Missing history columns: {index_name}"
        )

    df["DATE"] = pd.to_datetime(
        df[date_column],
        errors="coerce",
        dayfirst=True
    )

    df["CLOSE"] = pd.to_numeric(
        df[close_column].astype(str).str.replace(",", ""),
        errors="coerce"
    )

    df = (
        df.dropna(subset=["DATE", "CLOSE"])
        .sort_values("DATE")
        .drop_duplicates("DATE")
        .reset_index(drop=True)
    )

    if len(df) < 11:

        raise RuntimeError(
            f"Insufficient trading sessions: {index_name}"
        )

    return df


# =====================================================
# BUILD INDEX RANKING
# =====================================================

def build_index_ranking():

    official_names = get_official_index_names()

    missing = [
        name for name in INDEXES
        if normalize(name) not in official_names
    ]

    if missing:

        raise RuntimeError(
            "Official mapping missing these names: "
            + ", ".join(missing)
        )

    today = datetime.now(TZ).date()

    start_date = today - timedelta(days=365)

    results = []

    for index_name in INDEXES:

        logging.info(
            "Scanning index: %s",
            index_name
        )

        df = get_index_history(
            index_name,
            start_date,
            today
        )

        latest_close = float(
            df.iloc[-1]["CLOSE"]
        )

        previous_close = float(
            df.iloc[-11]["CLOSE"]
        )

        if previous_close <= 0:

            raise RuntimeError(
                f"Invalid previous close: {index_name}"
            )

        return_percent = (
            latest_close / previous_close - 1
        ) * 100

        results.append({

            "Index Name": index_name.title(),

            "CMP": round(
                latest_close,
                2
            ),

            "2 Week Return %": round(
                return_percent,
                2
            ),

            "TradingView URL": tradingview_url(
                index_name
            ),

            "Last Updated IST": datetime.now(
                TZ
            ).strftime("%d-%m-%Y %H:%M:%S")

        })

        time.sleep(0.2)

    if len(results) != 25:

        raise RuntimeError(
            "All 25 index rankings were not completed"
        )

    results.sort(
        key=lambda x: x["2 Week Return %"],
        reverse=True
    )

    for rank, row in enumerate(results, 1):
        row["Rank"] = rank

    logging.info("All 25 index scans completed")

    return results


# =====================================================
# OFFICIAL CONSTITUENTS
# =====================================================

def get_constituents(index_name):

    url = CONSTITUENT_URLS.get(
        normalize(index_name)
    )

    if not url:

        raise RuntimeError(
            f"No configured public constituent CSV: {index_name}"
        )

    response = SESSION.get(
        url,
        timeout=30
    )

    response.raise_for_status()

    df = pd.read_csv(
        StringIO(
            response.content.decode(
                "utf-8-sig",
                errors="replace"
            )
        )
    )

    symbol_column = next(
        (
            col for col in df.columns
            if normalize(col) == "SYMBOL"
        ),
        None
    )

    if symbol_column is None:

        raise RuntimeError(
            f"SYMBOL column missing: {index_name}"
        )

    symbols = sorted(
        set(
            df[symbol_column]
            .dropna()
            .astype(str)
            .str.strip()
            .str.upper()
        )
    )

    symbols = [
        symbol for symbol in symbols
        if re.fullmatch(
            r"[A-Z0-9&.-]+",
            symbol
        )
    ]

    if not symbols:

        raise RuntimeError(
            f"No constituents: {index_name}"
        )

    logging.info(
        "%s constituents loaded: %s",
        index_name,
        len(symbols)
    )

    return symbols


# =====================================================
# STOCK CLOSE DATA
# =====================================================

def extract_stock_close(data, ticker):

    if data is None or data.empty:
        return pd.Series(dtype=float)

    try:

        if isinstance(data.columns, pd.MultiIndex):

            if ticker in data.columns.get_level_values(0):

                close = data[ticker]["Close"]

            elif ticker in data.columns.get_level_values(1):

                close = data.xs(
                    ticker,
                    axis=1,
                    level=1
                )["Close"]

            else:

                return pd.Series(dtype=float)

        else:

            close = data["Close"]

        if isinstance(close, pd.DataFrame):
            close = close.iloc[:, 0]

        close = pd.to_numeric(
            close,
            errors="coerce"
        ).dropna()

        return close

    except Exception:

        return pd.Series(dtype=float)


# =====================================================
# TOP 8 STOCKS PER TOP 8 INDEX
# =====================================================

def build_top_stocks(index_rows):

    output = []

    current_date = datetime.now(
        TZ
    ).strftime("%d-%m-%Y")

    for index_row in index_rows[:8]:

        index_name = normalize(
            index_row["Index Name"]
        )

        logging.info(
            "Scanning stocks: %s",
            index_name
        )

        symbols = get_constituents(
            index_name
        )

        tickers = [
            symbol + ".NS"
            for symbol in symbols
        ]

        data = yf.download(
            tickers,
            period="1y",
            interval="1d",
            auto_adjust=True,
            group_by="ticker",
            threads=True,
            progress=False
        )

        candidates = []

        for symbol in symbols:

            ticker = symbol + ".NS"

            try:

                close = extract_stock_close(
                    data,
                    ticker
                )

                if len(close) < 201:
                    continue

                cmp = float(close.iloc[-1])

                if cmp <= 10:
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

                two_week_return = (
                    cmp / previous_close - 1
                ) * 100

                candidates.append({

                    "Sector Rank": index_row["Rank"],

                    "Sector / Index Name":
                    index_row["Index Name"],

                    "Date": current_date,

                    "Symbol": symbol,

                    "CMP": round(cmp, 2),

                    "EMA 200": round(ema200, 2),

                    "CMP to EMA 200 %": round(
                        (cmp / ema200 - 1) * 100,
                        2
                    ),

                    "2 Week Return %": round(
                        two_week_return,
                        2
                    ),

                    "TradingView URL":
                    tradingview_url(symbol)

                })

            except Exception as error:

                logging.warning(
                    "Stock skipped %s: %s",
                    symbol,
                    error
                )

        candidates.sort(
            key=lambda x: x["2 Week Return %"],
            reverse=True
        )

        for rank, row in enumerate(
            candidates[:8],
            1
        ):

            row["Stock Rank"] = rank

            output.append(row)

        logging.info(
            "%s: %s eligible stocks selected",
            index_name,
            min(8, len(candidates))
        )

    return output


# =====================================================
# GOOGLE SHEET UPDATE
# =====================================================

def update_google_sheet(index_rows, stock_rows=None):

    if not API_TOKEN or not APPS_SCRIPT_URL:

        raise RuntimeError(
            "Missing API_TOKEN or APPS_SCRIPT_WEB_APP_URL"
        )

    payload = {

        "action": "update",

        "token": API_TOKEN,

        "indexRows": index_rows,

        "stockUpdate": stock_rows is not None

    }

    if stock_rows is not None:
        payload["stockRows"] = stock_rows

    response = SESSION.post(
        APPS_SCRIPT_URL,
        json=payload,
        timeout=60
    )

    response.raise_for_status()

    try:
        result = response.json()

    except ValueError:

        raise RuntimeError(
            "Apps Script returned a non-JSON response"
        )

    if not result.get("ok"):

        raise RuntimeError(
            f"Apps Script error: {result}"
        )

    logging.info(
        "Google Sheet updated: %s",
        result
    )


# =====================================================
# MAIN
# =====================================================

def main():

    logging.info(
        "NSE 2 Week Index Ranking Scanner Started"
    )

    # All 25 indices must succeed before posting.
    index_rows = build_index_ranking()

    stock_rows = None

    try:

        stock_rows = build_top_stocks(
            index_rows
        )

    except Exception as error:

        logging.warning(
            "Top 8 Stocks not updated; old sheet data preserved: %s",
            error
        )

    update_google_sheet(
        index_rows,
        stock_rows
    )

    logging.info(
        "Scanner completed successfully"
    )


# =====================================================
# START
# =====================================================

if __name__ == "__main__":
    main()
