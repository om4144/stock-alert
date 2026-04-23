"""
news_data.py — Fetch company news with multiple fallback sources.

Priority order:
  1. NewsAPI (newsapi.org)  — requires NEWS_API key
  2. GNews API             — requires GNEWS_API key  (free tier available)
  3. RSS via feedparser    — no key needed (Yahoo Finance RSS)
"""

import os
import requests
from datetime import date, timedelta
from dotenv import load_dotenv

load_dotenv()

NEWS_API  = os.getenv("NEWS_API")
GNEWS_API = os.getenv("GNEWS_API")   # optional second source


# ─────────────────────────────────────────────────────────────────────────────
# Helper: normalise an article dict to a common shape
# ─────────────────────────────────────────────────────────────────────────────
def _norm(source, title, description, url, published_at):
    return {
        "source":      source or "Unknown",
        "title":       (title       or "").strip(),
        "description": (description or "").strip(),
        "url":         url          or "",
        "publishedAt": published_at or "",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Source 1 · NewsAPI
# ─────────────────────────────────────────────────────────────────────────────
def _fetch_newsapi(company_name: str, to_date: str) -> list:
    if not NEWS_API:
        return []
    params = {
        "q":        company_name,
        "sortBy":   "publishedAt",
        "searchIn": "title",
        "language": "en",
        "apiKey":   NEWS_API,
        "from":     str(date.today() - timedelta(days=7)),
        "to":       to_date,
        "pageSize": 5,
    }
    try:
        resp = requests.get(
            "https://newsapi.org/v2/everything",
            params=params,
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()

        # NewsAPI returns status:"error" with an HTTP 200 when the key is bad
        if data.get("status") == "error":
            print(f"[NewsAPI] error: {data.get('message')}")
            return []

        articles = data.get("articles", [])
        return [
            _norm(
                a["source"]["name"],
                a.get("title"),
                a.get("description"),
                a.get("url"),
                a.get("publishedAt"),
            )
            for a in articles[:5]
        ]
    except Exception as exc:
        print(f"[NewsAPI] exception: {exc}")
        return []


# ─────────────────────────────────────────────────────────────────────────────
# Source 2 · GNews  (https://gnews.io — free: 100 req/day)
# ─────────────────────────────────────────────────────────────────────────────
def _fetch_gnews(company_name: str) -> list:
    if not GNEWS_API:
        return []
    params = {
        "q":        company_name,
        "lang":     "en",
        "sortby":   "publishedAt",
        "max":      5,
        "apikey":   GNEWS_API,
    }
    try:
        resp = requests.get(
            "https://gnews.io/api/v4/search",
            params=params,
            timeout=15,
        )
        resp.raise_for_status()
        articles = resp.json().get("articles", [])
        return [
            _norm(
                a.get("source", {}).get("name"),
                a.get("title"),
                a.get("description"),
                a.get("url"),
                a.get("publishedAt"),
            )
            for a in articles[:5]
        ]
    except Exception as exc:
        print(f"[GNews] exception: {exc}")
        return []


# ─────────────────────────────────────────────────────────────────────────────
# Source 3 · Yahoo Finance RSS (no key)
# ─────────────────────────────────────────────────────────────────────────────
def _fetch_yahoo_rss(ticker_symbol: str) -> list:
    """
    ticker_symbol should be the yfinance/Yahoo ticker, e.g. BHARTIARTL.NS
    Falls back gracefully if feedparser is not installed.
    """
    try:
        import feedparser  # pip install feedparser
    except ImportError:
        return []

    # Yahoo Finance news RSS
    url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker_symbol}&region=IN&lang=en-IN"
    try:
        feed = feedparser.parse(url)
        results = []
        for entry in feed.entries[:5]:
            results.append(_norm(
                source       = "Yahoo Finance",
                title        = entry.get("title"),
                description  = entry.get("summary"),
                url          = entry.get("link"),
                published_at = entry.get("published"),
            ))
        return results
    except Exception as exc:
        print(f"[Yahoo RSS] exception: {exc}")
        return []


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────
def fetch_news(company_name: str, today: str, ticker_symbol: str = "") -> list:
    """
    Fetch up to 5 recent news articles for the given company.
    Tries NewsAPI → GNews → Yahoo RSS until at least one article is found.

    Parameters
    ----------
    company_name   : human-readable name  (e.g. "Bharti Airtel Limited")
    today          : YYYY-MM-DD string    (upper bound for NewsAPI query)
    ticker_symbol  : yfinance ticker      (used only for Yahoo RSS fallback)
    """
    articles = _fetch_newsapi(company_name, today)
    if articles:
        return articles

    articles = _fetch_gnews(company_name)
    if articles:
        return articles

    if ticker_symbol:
        articles = _fetch_yahoo_rss(ticker_symbol)

    return articles  # may be empty — callers handle that gracefully