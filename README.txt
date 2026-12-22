NSE 2 WEEK INDEX RANKING SCANNER
================================

PROJECT FILES
-------------
1. scanner.py
2. Code.gs
3. requirements.txt
4. .github/workflows/scanner.yml
5. README.txt


SCANNER FEATURES
----------------
1. Scans 25 configured NSE/Nifty indices.
2. Calculates 2 Week Return using 10 trading sessions.
3. Ranks indices from highest to lowest return.
4. Selects Top 8 indices.
5. Scans eligible stocks from their configured official
   constituent CSV files.
6. Selects Top 8 stocks per eligible index.
7. Calculates CMP and EMA 200.
8. Calculates CMP to EMA 200 percentage.
9. Calculates stock 2 Week Return.
10. Adds clickable TradingView CHART links.
11. Updates Google Sheets automatically.


GOOGLE SHEET TABS
-----------------
Index Ranking
Top 8 Stocks


INDEX RANKING COLUMNS
---------------------
Rank
Index Name
CMP
2 Week Return %
TradingView
Last Updated IST


TOP 8 STOCKS COLUMNS
-------------------
Sector Rank
Sector / Index Name
Stock Rank
Date
Symbol
CMP
EMA 200
CMP to EMA 200 %
2 Week Return %
TradingView


STOCK FILTERS
-------------
CMP must be above Rs. 10.
At least 201 closing-price records are required
for EMA 200 calculation.

Top 8 stocks are selected by 2 Week Return.


GOOGLE APPS SCRIPT SETUP
------------------------
1. Open your Google Sheet.
2. Open Extensions > Apps Script.
3. Replace the existing Code.gs with the supplied Code.gs.
4. Save the project.
5. Open Project Settings.
6. Add Script Property:

   Property: API_TOKEN
   Value: YOUR_SECRET_TOKEN

7. Deploy > Manage deployments.
8. Edit the Web App deployment.
9. Select New version.
10. Execute as: Me.
11. Who has access: Anyone.
12. Deploy.
13. Copy the Web App URL.


GITHUB SECRETS
--------------
Open GitHub repository:

Settings > Secrets and variables > Actions

Add these two repository secrets:

API_TOKEN
Value: Same token used in Apps Script.

APPS_SCRIPT_WEB_APP_URL
Value: Your deployed Apps Script Web App URL.


AUTOMATIC SCHEDULE
------------------
Monday to Friday
18:15 IST

GitHub Actions also supports manual execution
through workflow_dispatch.


IMPORTANT DATA LIMITATIONS
--------------------------
1. Index history is requested from the Nifty Indices
   historical-data endpoint.

2. The scanner checks official index-name mapping.
   If an index name or its historical data is unavailable,
   the complete index update stops rather than posting
   an incomplete ranking.

3. Stock constituents are read only from configured
   official public CSV sources.

4. No guessed or inferred index constituents are used.

5. If an official constituent CSV is unavailable for
   a selected index, the stock update may be skipped.
   The existing Top 8 Stocks tab is preserved.

6. Stock historical prices use Yahoo Finance through
   yfinance, a free third-party data source. Data may
   be delayed, incomplete, or unavailable for some symbols.

7. This scanner does not use paid data sources.


TRADINGVIEW
-----------
The TradingView column displays a clickable CHART link.

Chart URL format:
https://in.tradingview.com/chart/?symbol=NSE%3ASYMBOL


RUN MANUALLY
------------
GitHub repository > Actions
Select:
NSE 2 Week Index Ranking Scanner

Click:
Run workflow


END
---
