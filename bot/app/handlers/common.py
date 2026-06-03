"""Shared helpers, keyboard builders and LLM model constants used across all handlers."""
import logging
from html import escape

from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.constants import ParseMode

from app.services import token_store

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# Text helpers
# ──────────────────────────────────────────────

def esc(text: str) -> str:
    """HTML-escape a value for safe use in Telegram HTML messages."""
    return escape(str(text))


async def send(update: Update, text: str, **kwargs) -> None:
    """Reply with HTML parse mode."""
    await update.message.reply_text(text, parse_mode=ParseMode.HTML, **kwargs)


async def send_error(update: Update, message: str) -> None:
    await send(update, f"❌ {esc(message)}")


async def is_logged_in(user_id: int) -> bool:
    return await token_store.get_tokens(user_id) is not None


# ──────────────────────────────────────────────
# Keyboard builders
# ──────────────────────────────────────────────

def guest_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔑 Login", callback_data="action_login"),
            InlineKeyboardButton("📝 Register", callback_data="action_register"),
        ],
        [InlineKeyboardButton("🔐 Forgot Password?", callback_data="action_forgot_password")],
    ])


def main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("💬 New Chat", callback_data="action_newchat"),
            InlineKeyboardButton("📂 My Chats", callback_data="action_chats"),
        ],
        [
            InlineKeyboardButton("👤 Profile", callback_data="action_me"),
            InlineKeyboardButton("🤖 AI Model", callback_data="action_model"),
        ],
        [InlineKeyboardButton("🚪 Logout", callback_data="action_logout")],
    ])


def back_to_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🏠 Main Menu", callback_data="action_menu")],
    ])


def account_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("💬 New Chat", callback_data="action_newchat"),
            InlineKeyboardButton("📂 My Chats", callback_data="action_chats"),
        ],
        [
            InlineKeyboardButton("✏️ Edit Name", callback_data="action_edit_profile"),
            InlineKeyboardButton("🤖 AI Model", callback_data="action_model"),
        ],
        [InlineKeyboardButton("🚪 Logout", callback_data="action_logout")],
    ])


def login_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔐 Forgot Password?", callback_data="action_forgot_password")],
        [InlineKeyboardButton("📝 Register instead", callback_data="action_register")],
    ])


# ──────────────────────────────────────────────
# LLM model constants
# ──────────────────────────────────────────────

LLM_MODELS = [
    {"id": "gemini/gemini-2.5-flash",              "label": "Gemini 2.5 Flash",  "provider": "Google"},
    {"id": "gemini/gemini-2.5-pro",                "label": "Gemini 2.5 Pro",    "provider": "Google"},
    {"id": "openai/gpt-4o",                        "label": "GPT-4o",            "provider": "OpenAI"},
    {"id": "openai/gpt-4.1",                       "label": "GPT-4.1",           "provider": "OpenAI"},
    {"id": "anthropic/claude-3-5-sonnet-20241022", "label": "Claude 3.5 Sonnet", "provider": "Anthropic"},
]

MODEL_ID_TO_LABEL = {m["id"]: f"{m['label']} ({m['provider']})" for m in LLM_MODELS}


def model_keyboard(current_model_id: str) -> InlineKeyboardMarkup:
    rows = []
    for m in LLM_MODELS:
        check = "✅ " if m["id"] == current_model_id else ""
        rows.append([InlineKeyboardButton(
            f"{check}{m['label']} ({m['provider']})",
            callback_data=f"set_model:{m['id']}",
        )])
    rows.append([InlineKeyboardButton("🏠 Main Menu", callback_data="action_menu")])
    return InlineKeyboardMarkup(rows)
