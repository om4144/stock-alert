"""
app.py — StockPulse Flask application
User inputs: stock name, email, lower limit, upper limit.
Symbols are resolved automatically.
"""

from flask import Flask, jsonify, render_template, request

from stock_resolver import resolve_stock
from stock_data     import get_trading_dates, fetch_stock_data
from news_data      import fetch_news
from email_alert    import send_email
from db             import init_db, upsert_config, log_alert

app = Flask(__name__)
init_db()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/data", methods=["POST"])
def api_data():
    try:
        payload = request.get_json(force=True)

        stock_query = (payload.get("stock_name") or "").strip()
        recipient   = (payload.get("email")      or "").strip()
        lower_limit = payload.get("lower_limit")
        upper_limit = payload.get("upper_limit")

        if not stock_query:
            raise ValueError("Stock name is required.")
        if not recipient or "@" not in recipient:
            raise ValueError("A valid recipient email is required.")
        try:
            lower_limit = float(lower_limit)
            upper_limit = float(upper_limit)
        except (TypeError, ValueError):
            raise ValueError("Lower and upper limits must be numbers.")
        if lower_limit >= upper_limit:
            raise ValueError("Lower limit must be less than upper limit.")

        # ── Auto-resolve symbols ─────────────────────────────────────────────
        resolved      = resolve_stock(stock_query)
        company_name  = resolved["company_name"]
        ticker_symbol = resolved["ticker_symbol"]
        stock_symbol  = resolved["stock_symbol"]

        # ── Save config ──────────────────────────────────────────────────────
        config_id = upsert_config(
            company_name, stock_symbol, ticker_symbol,
            recipient, lower_limit, upper_limit,
        )

        # ── Market data ──────────────────────────────────────────────────────
        today, yesterday = get_trading_dates(ticker_symbol)
        today_close, yesterday_close, change = fetch_stock_data(
            stock_symbol, today, yesterday
        )

        # ── News ─────────────────────────────────────────────────────────────
        articles = fetch_news(company_name, today, ticker_symbol)

        # ── Alert logic ──────────────────────────────────────────────────────
        alert_sent   = False
        alert_reason = ""
        if change > upper_limit:
            alert_sent   = send_email(recipient, company_name, stock_symbol, change, articles)
            alert_reason = f"rose above +{upper_limit}% threshold"
        elif change < -abs(lower_limit):
            alert_sent   = send_email(recipient, company_name, stock_symbol, change, articles)
            alert_reason = f"fell below -{abs(lower_limit)}% threshold"

        # ── Log ──────────────────────────────────────────────────────────────
        log_alert(
            config_id       = config_id,
            company_name    = company_name,
            stock_symbol    = stock_symbol,
            change_pct      = change,
            direction       = "up" if change > 0 else "down",
            alert_sent      = alert_sent,
            alert_reason    = alert_reason,
            today_close     = today_close,
            yesterday_close = yesterday_close,
        )

        return jsonify({
            "status":          "ok",
            "company":         company_name,
            "stock":           stock_symbol,
            "ticker":          ticker_symbol,
            "today":           today,
            "yesterday":       yesterday,
            "today_close":     today_close,
            "yesterday_close": yesterday_close,
            "change_pct":      change,
            "direction":       "up" if change > 0 else "down",
            "symbol":          "🔺" if change > 0 else "🔻",
            "upper_limit":     upper_limit,
            "lower_limit":     lower_limit,
            "alert_sent":      alert_sent,
            "alert_reason":    alert_reason,
            "articles":        articles,
        })

    except Exception as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400


if __name__ == "__main__":
    app.run(debug=True)