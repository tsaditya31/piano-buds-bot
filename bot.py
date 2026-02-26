"""
Piano Buds Telegram Bot — entry point.

Setup:
    cd piano-buds-bot
    python -m venv venv && source venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env   # fill in TELEGRAM_BOT_TOKEN, ANTHROPIC_API_KEY, BOOKWHEN_API_KEY
    python bot.py

The bot:
- /start  → welcome message
- Any text → Claude agent answers using Bookwhen data
- Per-user conversation history kept in memory (resets on bot restart)
- Long responses are split at Telegram's 4096-character limit
"""

import logging
import os
from collections import defaultdict

import anthropic
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from agent import run_agent
from bookwhen import BookwhenClient

load_dotenv()

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TELEGRAM_MAX_LENGTH = 4096

# Allowlist of Telegram usernames permitted to use this bot (without @).
# To add more users, append their username to this set.
ALLOWED_USERNAMES = {"adi0881"}

# Per-user conversation history: user_id → list of message dicts
_histories: dict[int, list[dict]] = defaultdict(list)


def _is_allowed(update: Update) -> bool:
    username = (update.effective_user.username or "").lower()
    return username in {u.lower() for u in ALLOWED_USERNAMES}


def _split_message(text: str) -> list[str]:
    """Split a message into chunks that fit within Telegram's limit."""
    if len(text) <= TELEGRAM_MAX_LENGTH:
        return [text]
    chunks = []
    while text:
        chunks.append(text[:TELEGRAM_MAX_LENGTH])
        text = text[TELEGRAM_MAX_LENGTH:]
    return chunks


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update):
        return
    user_id = update.effective_user.id
    _histories[user_id].clear()
    await update.message.reply_text(
        "Hi! I'm the Piano Buds assistant. Ask me anything about your classes, "
        "schedules, or student bookings — for example:\n\n"
        "• What classes do I have this week?\n"
        "• Who's booked into tomorrow's lesson?\n"
        "• Show me all events next month."
    )


async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update):
        return
    user_id = update.effective_user.id
    user_text = update.message.text

    # Show typing indicator while processing
    await update.message.chat.send_action("typing")

    anthropic_client: anthropic.AsyncAnthropic = context.bot_data["anthropic_client"]
    bookwhen: BookwhenClient = context.bot_data["bookwhen"]
    history = _histories[user_id]

    try:
        reply = await run_agent(user_text, history, anthropic_client, bookwhen)
    except Exception as e:
        logger.exception("Agent error for user %s: %s", user_id, e)
        reply = "Sorry, something went wrong. Please try again in a moment."

    for chunk in _split_message(reply):
        await update.message.reply_text(chunk)


def main() -> None:
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    anthropic_api_key = os.environ["ANTHROPIC_API_KEY"]
    bookwhen_api_key = os.environ["BOOKWHEN_API_KEY"]

    anthropic_client = anthropic.AsyncAnthropic(api_key=anthropic_api_key)
    bookwhen = BookwhenClient(api_key=bookwhen_api_key)

    app = Application.builder().token(token).build()
    app.bot_data["anthropic_client"] = anthropic_client
    app.bot_data["bookwhen"] = bookwhen

    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))

    logger.info("Bot started")
    print("Bot started")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
