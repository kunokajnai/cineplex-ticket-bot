import asyncio
import os
from bs4 import BeautifulSoup
from curl_cffi import requests
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# --- CONFIGURATION ---
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "")
PROXY_URL = os.environ.get("PROXY_URL", "").strip()
THEATER_URL = "https://starcineplex.com/movies/avengers-doomsday"
CHECK_INTERVAL_SECONDS = 60  # Check every 1 minute

REQUIRED_PRESENT_PHRASES = [
    "now showing",
    "pick a showtime",
]

REQUIRED_ABSENT_PHRASES = [
    "coming soon",
    "bookings open closer to release",
]

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://starcineplex.com/",
}


def check_ticket_availability() -> tuple[bool, str]:
    """
    Returns (True, summary) only when all required phrases are present
    and all 'not-yet-open' phrases are absent from the page text.
    """
    proxies = {"http": PROXY_URL, "https": PROXY_URL} if PROXY_URL else None

    try:
        with requests.Session(impersonate="chrome", timeout=15) as session:
            session.get("https://starcineplex.com/", headers=HEADERS, proxies=proxies)
            response = session.get(THEATER_URL, headers=HEADERS, proxies=proxies)
            response.raise_for_status()
            html = response.text
    except Exception as e:
        print(f"[!] Error fetching webpage: {e}")
        return False, ""

    soup = BeautifulSoup(html, "html.parser")
    page_text = " ".join(soup.get_text().lower().split())

    has_required = all(phrase in page_text for phrase in REQUIRED_PRESENT_PHRASES)
    missing_placeholder = all(phrase not in page_text for phrase in REQUIRED_ABSENT_PHRASES)

    if has_required and missing_placeholder:
        return True, "Found 'now showing' + 'pick a showtime' (pre-release text gone)"

    return False, ""


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = (
        "🎟️ *Movie Ticket Bot Active!*\n\n"
        "Commands:\n"
        "• `/status` - Check if background monitoring is running\n"
        "• `/check` - Force an instant live check on Star Cineplex"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🟢 *Bot status:* Live and checking Star Cineplex every 1 minute.",
        parse_mode="Markdown",
    )


async def check_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔍 Checking Star Cineplex right now...")
    found, detail = check_ticket_availability()

    if found:
        msg = (
            f"🚨 *TICKETS FOUND!* 🚨\n\n"
            f"Condition met: *{detail}*\n\n"
            f"[Click here to buy tickets]({THEATER_URL})"
        )
    else:
        msg = "❌ Tickets aren't live yet. Still monitoring!"

    await update.message.reply_text(msg, parse_mode="Markdown")


async def run_single_check(app):
    print("Checking Star Cineplex...")
    found, detail = check_ticket_availability()

    if found and CHAT_ID:
        msg = (
            f"🚨 *STAR CINEPLEX TICKETS UPDATED!* 🚨\n\n"
            f"Condition met: *{detail}*\n\n"
            f"[Click here to check tickets]({THEATER_URL})"
        )
        try:
            await app.bot.send_message(chat_id=CHAT_ID, text=msg, parse_mode="Markdown")
        except Exception as e:
            print(f"[!] Failed to send match notification: {e}")
        return True
    return False


async def automatic_monitoring(app):
    """Background task that checks immediately, then every 1 minute."""
    if CHAT_ID:
        try:
            await app.bot.send_message(
                chat_id=CHAT_ID,
                text="🎟️ *Movie Ticket Bot Deployed & Monitoring!*",
                parse_mode="Markdown",
            )
        except Exception as e:
            print(f"[!] Failed to send startup notification: {e}")

    if await run_single_check(app):
        return

    while True:
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)
        if await run_single_check(app):
            break


async def post_init(app):
    asyncio.create_task(automatic_monitoring(app))


def main():
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN environment variable is missing.")
    print("🤖 Starting interactive Telegram bot...")
    app = ApplicationBuilder().token(BOT_TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("check", check_command))

    app.run_polling()


if __name__ == "__main__":
    main()
