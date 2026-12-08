#This project is mostly for learning purposes, and it took about 5 90 minute sessions to complete. I learned a lot and grasped lots of new concepts such as async programming, API calls, and the Telegram Bot API. I also learned how to program using OOP concepts, and how to use the Telegram Bot API
#I also understood APIs and how the engineering of a production level code works,how to think like a engineer and choose the optimized solution for problems and learn to actually "learn"
#At the end of this project, I am happy to say i can explain each line,how the logic works, and how the code is structured
import os
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    CallbackQueryHandler,
    ConversationHandler,
    MessageHandler,
    filters,
)
import httpx

load_dotenv()

TYPING_PRICE = 0

COINS = {
    "BTC": "XBTUSD",
    "ETH": "ETHUSD",
    "SOL": "SOLUSD",
    "LINK": "LINKUSD",
    "ZEC": "ZECUSD",
    "GRT": "GRTUSD",
    "XRP": "XRPUSD",
    "TON": "TONUSD",
    "SUI": "SUIUSD",
}


def main_menu_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton("Choose a Coin", callback_data="menu_coins"),
            InlineKeyboardButton("Live Prices", callback_data="menu_live"),
        ],
        [
            InlineKeyboardButton("🔔 My Alerts", callback_data="menu_alerts"),
        ],
    ]
    return InlineKeyboardMarkup(keyboard)


async def get_prices(pairs: list[str]) -> dict:
    url = "https://api.kraken.com/0/public/Ticker"
    params = {"pair": ",".join(pairs)}
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        result = response.json()["result"]

        prices = {}
        for pair in pairs:
            matched_key = next(
                (k for k in result if k == pair or k.endswith(pair.replace("USD", "ZUSD"))),
                None,
            )
            if matched_key:
                prices[pair] = float(result[matched_key]["c"][0])
        return prices


async def get_cached_prices(context: ContextTypes.DEFAULT_TYPE) -> dict:
    if "prices" not in context.bot_data:
        context.bot_data["prices"] = await get_prices(list(COINS.values()))
    return context.bot_data["prices"]


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Welcome to Market Reminder! What would you like to do?",
        reply_markup=main_menu_keyboard(),
    )


async def button_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "menu_live":
        data = await get_cached_prices(context)

        lines = ["📊 Live Prices:\n"]
        for symbol, pair in COINS.items():
            price = data[pair]
            lines.append(f"• {symbol}: ${price:,}")

        back_btn = [[InlineKeyboardButton("« Back", callback_data="menu_main")]]
        await query.edit_message_text(
            "\n".join(lines), reply_markup=InlineKeyboardMarkup(back_btn)
        )

    elif query.data == "menu_coins":
        buttons = [
            InlineKeyboardButton(symbol, callback_data=f"coin_{symbol}")
            for symbol in COINS
        ]
        keyboard = [buttons[i : i + 3] for i in range(0, len(buttons), 3)]
        keyboard.append([InlineKeyboardButton("« Back", callback_data="menu_main")])

        await query.edit_message_text(
            "Select a coin:", reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif query.data.startswith("coin_"):
        coin = query.data.replace("coin_", "")
        pair = COINS[coin]
        data = await get_cached_prices(context)
        price = data[pair]

        keyboard = [
            [InlineKeyboardButton("🔔 Set Price Reminder", callback_data=f"remind_{coin}")],
            [InlineKeyboardButton("« Back to Coins", callback_data="menu_coins")],
        ]
        await query.edit_message_text(
            f"{coin}\nPrice now: ${price:,}",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif query.data == "menu_alerts":
        all_alerts = context.bot_data.get("alerts", [])
        user_alerts = [
            (i, alert)
            for i, alert in enumerate(all_alerts)
            if alert["chat_id"] == query.message.chat_id
        ]

        if not user_alerts:
            keyboard = [[InlineKeyboardButton("« Back", callback_data="menu_main")]]
            await query.edit_message_text(
                "You have no active alerts.",
                reply_markup=InlineKeyboardMarkup(keyboard),
            )
            return

        lines = ["🔔 Your Active Alerts (tap to delete):\n"]
        keyboard = []
        for idx, alert in user_alerts:
            coin = alert["coin"]
            direction = alert["direction"]
            target = alert["target_price"]
            lines.append(f"• {coin} {direction} ${target:,}")
            keyboard.append(
                [InlineKeyboardButton(f"❌ Delete {coin} (${target:,})", callback_data=f"del_{idx}")]
            )

        keyboard.append([InlineKeyboardButton("« Back", callback_data="menu_main")])
        await query.edit_message_text(
            "\n".join(lines), reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif query.data.startswith("del_"):
        idx = int(query.data.replace("del_", ""))
        all_alerts = context.bot_data.get("alerts", [])
        if 0 <= idx < len(all_alerts):
            removed = all_alerts.pop(idx)
            await query.edit_message_text(
                f"🗑️ Deleted alert for {removed['coin']} (${removed['target_price']:,}).",
                reply_markup=main_menu_keyboard(),
            )

    elif query.data == "menu_main":
        await query.edit_message_text(
            "Welcome to Market Reminder! What would you like to do?",
            reply_markup=main_menu_keyboard(),
        )


async def start_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    coin = query.data.replace("remind_", "")
    context.user_data["remind_coin"] = coin
    await query.edit_message_text(
        f"Send your target price in USD for {coin} (or tap /cancel to abort):"
    )
    return TYPING_PRICE


async def save_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        target_price = float(update.message.text.strip())
    except ValueError:
        await update.message.reply_text("Please send a valid number (e.g. 53000):")
        return TYPING_PRICE

    if target_price <= 0:
        await update.message.reply_text("Price must be greater than 0. Try again:")
        return TYPING_PRICE

    coin = context.user_data["remind_coin"]
    pair = COINS[coin]
    data = await get_cached_prices(context)
    current_price = data[pair]

    if target_price == current_price:
        await update.message.reply_text(
            f"{coin} is already at ${current_price:,}. Send a higher or lower target price:"
        )
        return TYPING_PRICE

    direction = "above" if target_price > current_price else "below"

    context.bot_data.setdefault("alerts", []).append({
        "chat_id": update.effective_chat.id,
        "coin": coin,
        "target_price": target_price,
        "direction": direction,
    })

    await update.message.reply_text(
        f"✅ Alert set! I will notify you when {coin} goes {direction} ${target_price:,} "
        f"(current: ${current_price:,}).",
        reply_markup=main_menu_keyboard(),
    )
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Reminder setup cancelled.",
        reply_markup=main_menu_keyboard(),
    )
    return ConversationHandler.END


async def update_prices_and_check_alerts(context: ContextTypes.DEFAULT_TYPE):
    all_pairs = list(COINS.values())
    prices = await get_prices(all_pairs)
    context.bot_data["prices"] = prices

    alerts = context.bot_data.get("alerts", [])
    if not alerts:
        return

    remaining_alerts = []
    for alert in alerts:
        coin = alert["coin"]
        pair = COINS[coin]
        current_price = prices[pair]
        target = alert["target_price"]
        direction = alert["direction"]

        triggered = (
            (direction == "above" and current_price >= target) or
            (direction == "below" and current_price <= target)
        )

        if triggered:
            await context.bot.send_message(
                chat_id=alert["chat_id"],
                text=(
                    f"🚨 {coin} Price Alert!\n"
                    f"{coin} went {direction} ${target:,}\n"
                    f"Current price: ${current_price:,}"
                ),
            )
        else:
            remaining_alerts.append(alert)

    context.bot_data["alerts"] = remaining_alerts


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")


def run_health_server():
    server = HTTPServer(("0.0.0.0", 7860), HealthHandler)
    server.serve_forever()


threading.Thread(target=run_health_server, daemon=True).start()

conv_handler = ConversationHandler(
    entry_points=[CallbackQueryHandler(start_reminder, pattern="^remind_")],
    states={
        TYPING_PRICE: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, save_price)
        ],
    },
    fallbacks=[CommandHandler("cancel", cancel)],
)

token = os.getenv("BOT_TOKEN")
if not token:
    raise RuntimeError("BOT_TOKEN not found! Check your .env file.")

app = ApplicationBuilder().token(token).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(conv_handler)
app.add_handler(CallbackQueryHandler(button_click))
app.job_queue.run_repeating(update_prices_and_check_alerts, interval=20, first=1)
app.run_polling()