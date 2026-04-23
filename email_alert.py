import os
import smtplib
from dotenv import load_dotenv

load_dotenv()

MY_GMAIL = os.getenv("GMAIL_USER")
PASSWORD = os.getenv("GMAIL_PASSWORD")


def send_email(recipient, company_name, stock_symbol, change_in_stock, articles):
    """Send an email alert with top 3 news articles when a price threshold is crossed."""
    emoji = "🔺" if change_in_stock > 0 else "🔻"
    change = "Increase" if change_in_stock > 0 else "Decrease"

    body = ""
    for art in articles[:3]:
        body += f"Headline : {art['title']}\nBrief: {art['description']}\n\n"

    mail_message = (
        f"Subject : {change} in {company_name} Stock Price\n\n"
        f"{stock_symbol} : {emoji} {change_in_stock}%\n\n{body}"
    )

    with smtplib.SMTP("smtp.gmail.com", 587) as conn:
        conn.starttls()
        conn.login(user=MY_GMAIL, password=PASSWORD)
        conn.sendmail(
            from_addr=MY_GMAIL,
            to_addrs=recipient,
            msg=mail_message.encode("utf-8"),
        )
    return True
