"""Profile handlers: /me, /editprofile and related step + callbacks."""
import logging

from telegram import Update, Bot
from telegram.constants import ParseMode

from app.services.lux_client import LuxApiError
from app.services import token_store
from app.handlers.common import (
    esc, send, send_error,
    is_logged_in,
    guest_keyboard, account_keyboard,
)
from app.handlers.loaders import typing_action

logger = logging.getLogger(__name__)

lux = None  # type: ignore[assignment]
_bot: Bot | None = None


# ──────────────────────────────────────────────
# Commands
# ──────────────────────────────────────────────

async def handle_me(update: Update) -> None:
    user_id = update.effective_user.id
    tokens = await token_store.get_tokens(user_id)
    if not tokens:
        await update.message.reply_text(
            "⚠️ You're not logged in.",
            parse_mode=ParseMode.HTML,
            reply_markup=guest_keyboard(),
        )
        return
    async with typing_action(_bot, update.message.chat_id):
        try:
            user = await lux.get_me(tokens["access_token"])
            await update.message.reply_text(
                _profile_text(user),
                parse_mode=ParseMode.HTML,
                reply_markup=account_keyboard(),
            )
        except LuxApiError as exc:
            await send_error(update, exc.message)


async def handle_edit_profile(update: Update) -> None:
    user_id = update.effective_user.id
    if not await is_logged_in(user_id):
        await update.message.reply_text(
            "⚠️ You're not logged in.",
            parse_mode=ParseMode.HTML,
            reply_markup=guest_keyboard(),
        )
        return
    await token_store.save_state(user_id, {"awaiting": "edit_profile_name"})
    await send(update, "✏️ <b>Edit Profile</b>\n\nEnter your new <b>display name</b>:")


# ──────────────────────────────────────────────
# Step
# ──────────────────────────────────────────────

async def step_edit_profile_name(update: Update, state: dict) -> None:
    name = update.message.text.strip()
    user_id = update.effective_user.id
    if not name:
        await send(update, "⚠️ Name cannot be empty. Please enter your <b>display name</b>:")
        return
    async with typing_action(_bot, update.message.chat_id):
        try:
            user = await lux.update_profile(user_id, name)
            await token_store.clear_state(user_id)
            await update.message.reply_text(
                f"✅ Profile updated! Your name is now <b>{esc(user.get('name', name))}</b>.",
                parse_mode=ParseMode.HTML,
                reply_markup=account_keyboard(),
            )
        except LuxApiError as exc:
            await send_error(update, exc.message)
            await token_store.clear_state(user_id)


# ──────────────────────────────────────────────
# Callbacks
# ──────────────────────────────────────────────

async def cb_me(query, user_id: int) -> None:
    tokens = await token_store.get_tokens(user_id)
    if not tokens:
        await query.edit_message_text("⚠️ You're not logged in.", parse_mode=ParseMode.HTML, reply_markup=guest_keyboard())
        return
    try:
        user = await lux.get_me(tokens["access_token"])
        await query.edit_message_text(
            _profile_text(user),
            parse_mode=ParseMode.HTML,
            reply_markup=account_keyboard(),
        )
    except LuxApiError as exc:
        await query.edit_message_text(f"❌ {esc(exc.message)}")


async def cb_edit_profile(query, user_id: int) -> None:
    if not await is_logged_in(user_id):
        await query.edit_message_text("⚠️ You're not logged in.", parse_mode=ParseMode.HTML, reply_markup=guest_keyboard())
        return
    await token_store.save_state(user_id, {"awaiting": "edit_profile_name"})
    await query.edit_message_text(
        "✏️ <b>Edit Profile</b>\n\nEnter your new <b>display name</b>:",
        parse_mode=ParseMode.HTML,
    )


# ──────────────────────────────────────────────
# Internal helper
# ──────────────────────────────────────────────

def _profile_text(user: dict) -> str:
    name = esc(user.get("name", "—"))
    email = esc(user.get("email", "—"))
    role_raw = user.get("role", "—")
    role = esc(role_raw.get("name", "—") if isinstance(role_raw, dict) else role_raw)
    return (
        f"👤 <b>Your Profile</b>\n\n"
        f"<b>Name:</b> {name}\n"
        f"<b>Email:</b> {email}\n"
        f"<b>Role:</b> {role}"
    )
