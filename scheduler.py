"""
scheduler.py — StockPulse daily alert runner
============================================
Runs automatically every day at 11:00 AM (IST by default).
For each active tracker config in the database it:
  1. Fetches the latest stock data
  2. Fetches recent news
  3. Sends an email alert if a price threshold is crossed
  4. Logs the result back to the DB

Usage
-----
    # Run immediately once (useful for testing):
    python scheduler.py --run-now

    # Start the scheduler (blocks forever, fires at 11:00 AM daily):
    python scheduler.py

Deploy options
--------------
A) Keep this process running on your server (systemd / screen / PM2).
B) Use a system cron instead — add to crontab:
       0 11 * * * cd /path/to/stockpulse && python scheduler.py --run-now >> logs/scheduler.log 2>&1
"""

import sys
import logging
from datetime import datetime
import pytz
from apscheduler.schedulers.blocking import BlockingScheduler

from db          import init_db, get_active_configs, log_alert
from stock_data  import get_trading_dates, fetch_stock_data
from news_data   import fetch_news
from email_alert import send_email

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level   = logging.INFO,
    format  = "%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt = "%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("logs/scheduler.log", encoding="utf-8"),
    ],
)
log = logging.getLogger("stockpulse.scheduler")

IST = pytz.timezone("Asia/Kolkata")


# ─────────────────────────────────────────────────────────────────────────────
def process_one_config(cfg):
    """Process a single tracker_config row. Returns a summary dict."""
    cid           = cfg["id"]
    company_name  = cfg["company_name"]
    stock_symbol  = cfg["stock_symbol"]
    ticker_symbol = cfg["ticker_symbol"]
    recipient     = cfg["email"]
    lower_limit   = float(cfg["lower_limit"])
    upper_limit   = float(cfg["upper_limit"])

    log.info("Processing config #%d  %-30s  (%s)", cid, company_name, stock_symbol)

    try:
        today, yesterday = get_trading_dates(ticker_symbol)
        today_close, yesterday_close, change = fetch_stock_data(
            stock_symbol, today, yesterday
        )
        articles = fetch_news(company_name, today, ticker_symbol)

        alert_sent   = False
        alert_reason = ""

        if change > upper_limit:
            alert_sent   = send_email(recipient, company_name, stock_symbol, change, articles)
            alert_reason = f"rose above +{upper_limit}% threshold"
            log.info("  🔺 +%.2f%% — ALERT SENT to %s", change, recipient)

        elif change < -abs(lower_limit):
            alert_sent   = send_email(recipient, company_name, stock_symbol, change, articles)
            alert_reason = f"fell below -{abs(lower_limit)}% threshold"
            log.info("  🔻 %.2f%% — ALERT SENT to %s", change, recipient)

        else:
            log.info("  ↔  %.2f%% — within thresholds, no alert sent", change)

        log_alert(
            config_id       = cid,
            company_name    = company_name,
            stock_symbol    = stock_symbol,
            change_pct      = change,
            direction       = "up" if change > 0 else "down",
            alert_sent      = alert_sent,
            alert_reason    = alert_reason,
            today_close     = today_close,
            yesterday_close = yesterday_close,
        )
        return {"ok": True, "config_id": cid, "change": change, "alert_sent": alert_sent}

    except Exception as exc:
        log.error("  ERROR for config #%d: %s", cid, exc)
        return {"ok": False, "config_id": cid, "error": str(exc)}


# ─────────────────────────────────────────────────────────────────────────────
def run_daily_job():
    """The job that fires every morning."""
    now = datetime.now(IST)
    log.info("=" * 60)
    log.info("Daily job started at %s IST", now.strftime("%Y-%m-%d %H:%M:%S"))
    log.info("=" * 60)

    configs = get_active_configs()
    if not configs:
        log.info("No active tracker configs found — nothing to do.")
        return

    log.info("Found %d active config(s).", len(configs))
    results = [process_one_config(cfg) for cfg in configs]

    ok_count   = sum(1 for r in results if r["ok"])
    err_count  = len(results) - ok_count
    alert_count= sum(1 for r in results if r.get("alert_sent"))

    log.info("-" * 60)
    log.info(
        "Done. Total: %d | OK: %d | Errors: %d | Alerts sent: %d",
        len(results), ok_count, err_count, alert_count,
    )


# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import os
    os.makedirs("logs", exist_ok=True)

    # Ensure DB tables exist
    init_db()

    # ── --run-now flag: execute immediately and exit ──────────────────────────
    if "--run-now" in sys.argv:
        log.info("--run-now flag detected. Running job immediately.")
        run_daily_job()
        log.info("Done. Exiting.")
        sys.exit(0)

    # ── Scheduler: fire every day at 11:00 AM IST ────────────────────────────
    scheduler = BlockingScheduler(timezone=IST)
    scheduler.add_job(
        func    = run_daily_job,
        trigger = "cron",
        hour    = 11,
        minute  = 0,
        id      = "daily_stock_alert",
        name    = "Daily Stock Alert — 11:00 AM IST",
    )

    log.info("Scheduler started. Next job will fire at 11:00 AM IST daily.")
    log.info("Press Ctrl+C to stop.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler stopped.")