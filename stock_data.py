import os
import requests
import yfinance as yf
from dotenv import load_dotenv

load_dotenv()

STOCK_API = os.getenv("STOCK_API")


def get_trading_dates(ticker_symbol):
    """Use yfinance to determine the last two valid trading dates."""
    stock = yf.Ticker(ticker_symbol)
    hist = stock.history(period="5d")
    if len(hist) < 3:
        raise ValueError(
            f"Not enough trading data for ticker '{ticker_symbol}'. Check the symbol."
        )
    today = str(hist.iloc[-2].name.date())
    yesterday = str(hist.iloc[-3].name.date())
    return today, yesterday


def fetch_stock_data(stock_symbol, today, yesterday):
    """Fetch daily closing prices from Alpha Vantage and compute % change."""
    params = {
        "function": "TIME_SERIES_DAILY",
        "symbol": stock_symbol,
        "apikey": STOCK_API,
    }
    resp = requests.get(
        "https://www.alphavantage.co/query", params=params, timeout=15
    )
    resp.raise_for_status()
    body = resp.json()

    if "Time Series (Daily)" not in body:
        note = body.get("Note") or body.get("Information") or "Unknown Alpha Vantage error."
        raise ValueError(f"Alpha Vantage: {note}")

    series = body["Time Series (Daily)"]
    if today not in series or yesterday not in series:
        available = list(series.keys())[:5]
        raise ValueError(
            f"Dates {today}/{yesterday} not in data. Available: {available}"
        )

    today_close = float(series[today]["4. close"])
    yesterday_close = float(series[yesterday]["4. close"])
    change = round(((today_close - yesterday_close) / yesterday_close) * 100, 2)
    return today_close, yesterday_close, change
