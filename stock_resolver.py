"""
stock_resolver.py — Auto-resolve ticker & Alpha Vantage symbol from a stock name.

Given a plain name like "Bharti Airtel" or "Reliance Industries", this module:
  1. Uses yfinance.Search to find the best matching ticker (Yahoo Finance)
  2. Derives the Alpha Vantage symbol from the Yahoo ticker
  3. Returns company_name, ticker_symbol, stock_symbol (Alpha Vantage)

Indian exchanges: .NS = NSE, .BO = BSE  →  Alpha Vantage uses .BSE / .NSE suffixes
"""

import re
import yfinance as yf


# ── Exchange suffix mapping ───────────────────────────────────────────────────
# Yahoo Finance suffix  →  Alpha Vantage suffix
_EXCHANGE_MAP = {
    ".NS": ".NSE",    # NSE India
    ".BO": ".BSE",    # BSE India
    ".L":  ".LON",    # London
    ".PA": ".PAR",    # Paris
    ".DE": ".FRA",    # Frankfurt
    ".HK": ".HKG",    # Hong Kong
    ".T":  ".TYO",    # Tokyo
    # US stocks have no suffix in either system — handled separately
}


def _yahoo_to_alphavantage(yahoo_ticker: str) -> str:
    """Convert a Yahoo Finance ticker to an Alpha Vantage symbol."""
    for yf_suffix, av_suffix in _EXCHANGE_MAP.items():
        if yahoo_ticker.upper().endswith(yf_suffix.upper()):
            base = yahoo_ticker[: -len(yf_suffix)]
            return f"{base}{av_suffix}"
    # US / global stocks with no suffix
    return yahoo_ticker.upper()


def resolve_stock(query: str) -> dict:
    """
    Resolve a plain-language stock name/query to structured symbols.

    Parameters
    ----------
    query : str
        e.g. "Bharti Airtel", "TCS", "RELIANCE", "Apple Inc"

    Returns
    -------
    dict with keys:
        company_name   – canonical long name from Yahoo
        ticker_symbol  – Yahoo / yfinance ticker   (e.g. BHARTIARTL.NS)
        stock_symbol   – Alpha Vantage symbol      (e.g. BHARTIARTL.NSE)
        exchange       – exchange code string
        currency       – currency code (INR, USD …)

    Raises
    ------
    ValueError if no match is found.
    """
    query = query.strip()

    # ── Step 1: Try yfinance Search ───────────────────────────────────────────
    try:
        search   = yf.Search(query, max_results=10)
        quotes   = search.quotes or []
    except Exception as exc:
        quotes = []

    # ── Step 2: Filter to equity instruments only ─────────────────────────────
    equity_quotes = [
        q for q in quotes
        if q.get("quoteType", "").upper() in ("EQUITY", "STOCK", "")
    ]
    candidates = equity_quotes or quotes  # fall back to all if none typed as equity

    if not candidates:
        # ── Step 3: Last-resort — treat query itself as a ticker ──────────────
        # Try appending .NS and .BO for Indian stocks
        for suffix in ["", ".NS", ".BO"]:
            test = (query.upper() + suffix).strip(".")
            ticker_obj = yf.Ticker(test)
            try:
                hist = ticker_obj.history(period="5d")
                if not hist.empty:
                    info = ticker_obj.fast_info
                    return {
                        "company_name":  getattr(info, "display_name", None) or test,
                        "ticker_symbol": test,
                        "stock_symbol":  _yahoo_to_alphavantage(test),
                        "exchange":      getattr(info, "exchange", ""),
                        "currency":      getattr(info, "currency", ""),
                    }
            except Exception:
                continue
        raise ValueError(
            f"Could not find a stock matching '{query}'. "
            "Please try a more specific name or the ticker symbol directly "
            "(e.g. 'RELIANCE.NS' or 'TCS.NS')."
        )

    # ── Step 4: Pick the best candidate ──────────────────────────────────────
    # Prefer exact symbol match, then Indian exchanges, then first result
    query_upper = query.upper().replace(" ", "")

    def _score(q):
        sym  = (q.get("symbol") or "").upper()
        exch = (q.get("exchange") or "").upper()
        score = 0
        # Exact symbol match
        if sym.replace(".NS", "").replace(".BO", "") == query_upper:
            score += 100
        # Indian exchange preference
        if exch in ("NSI", "BSE", "BSI"):
            score += 10
        if sym.endswith(".NS"):
            score += 5
        return score

    candidates.sort(key=_score, reverse=True)
    best = candidates[0]

    ticker_symbol = best.get("symbol", "").strip()
    if not ticker_symbol:
        raise ValueError(f"Resolved candidate has no symbol: {best}")

    # Canonical name: prefer longname > shortname > query
    company_name = (
        best.get("longname")
        or best.get("shortname")
        or best.get("name")
        or query
    ).strip()

    stock_symbol = _yahoo_to_alphavantage(ticker_symbol)

    return {
        "company_name":  company_name,
        "ticker_symbol": ticker_symbol,
        "stock_symbol":  stock_symbol,
        "exchange":      best.get("exchange", ""),
        "currency":      best.get("currency", ""),
    }