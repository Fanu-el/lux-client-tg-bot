import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from telegram import Bot, BotCommand, Update

from app.settings import settings
from app.handlers import handle_message, handle_callback_query, init as init_handlers

import utils.transport
import utils.session
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Lux Telegram Bot")
bot = Bot(token=settings.telegram_token)

# Inject bot instance into handlers that need it for loaders
init_handlers(bot)


def _build_webhook_target() -> str:
    if not settings.webhook_url:
        raise HTTPException(400, detail="WEBHOOK_URL is not configured")
    target = settings.webhook_url.strip()
    path = settings.webhook_path
    if target.rstrip("/").endswith(path.rstrip("/")):
        return target.rstrip("/")
    return f"{target.rstrip('/')}{path}"


# ──────────────────────────────────────────────
# Webhook endpoint
# ──────────────────────────────────────────────

@app.post("/webhook")
async def telegram_webhook(request: Request) -> JSONResponse:
    payload = await request.json()
    update = Update.de_json(payload, bot)

    if update.message:
        await handle_message(update)
    elif update.callback_query:
        await handle_callback_query(update)

    return JSONResponse({"ok": True})


# ──────────────────────────────────────────────
# Management endpoints
# ──────────────────────────────────────────────

@app.get("/set_commands")
async def set_commands() -> dict:
    """Register bot commands with Telegram."""
    commands = [
        BotCommand("start", "Welcome screen"),
        BotCommand("menu", "Show main menu"),
        BotCommand("help", "Show all commands"),
        BotCommand("register", "Create a new account"),
        BotCommand("login", "Sign in to your account"),
        BotCommand("forgotpassword", "Reset your password"),
        BotCommand("logout", "Sign out"),
        BotCommand("me", "View your profile"),
        BotCommand("newchat", "Start a new chat session"),
        BotCommand("chats", "List & switch between chats"),
        BotCommand("deletechat", "Delete a chat session"),
        BotCommand("renamechat", "Rename the active chat"),
        BotCommand("editprofile", "Edit your display name"),
        BotCommand("model", "Select AI model"),
    ]
    result = await bot.set_my_commands(commands)
    if not result:
        raise HTTPException(500, detail="Failed to set bot commands")
    return {"status": "commands registered"}


@app.get("/set_webhook")
async def set_webhook() -> dict:
    """Register the webhook URL with Telegram."""
    webhook_target = _build_webhook_target()
    result = await bot.set_webhook(webhook_target)
    if not result:
        raise HTTPException(500, detail="Failed to register webhook")
    return {"webhook": webhook_target}


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
