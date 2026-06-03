"""Auth handlers: /login, /register, /logout and all multi-step flows."""
import logging

from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton, Bot
from telegram.constants import ParseMode

from app.services.lux_client import LuxApiError
from app.services import token_store
from app.handlers.common import (
    esc, send, send_error,
    is_logged_in,
    guest_keyboard, main_menu_keyboard, login_keyboard,
)
from app.handlers.loaders import typing_action

logger = logging.getLogger(__name__)

lux = None  # type: ignore[assignment]
_bot: Bot | None = None  # injected alongside lux


# ──────────────────────────────────────────────
# Commands
# ──────────────────────────────────────────────

async def handle_login(update: Update) -> None:
    user_id = update.effective_user.id
    if await is_logged_in(user_id):
        await update.message.reply_text(
            "✅ You're already logged in. Just send a message to chat!",
            parse_mode=ParseMode.HTML,
            reply_markup=main_menu_keyboard(),
        )
        return
    await token_store.save_state(user_id, {"awaiting": "login_email"})
    await update.message.reply_text(
        "🔑 <b>Login</b>\n\nPlease enter your <b>email address</b>:",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔐 Forgot Password?", callback_data="action_forgot_password"),
        ]]),
    )


async def handle_register(update: Update) -> None:
    user_id = update.effective_user.id
    if await is_logged_in(user_id):
        await update.message.reply_text(
            "✅ You already have an active session.",
            parse_mode=ParseMode.HTML,
            reply_markup=main_menu_keyboard(),
        )
        return
    await token_store.save_state(user_id, {"awaiting": "register_name"})
    await send(update, "📝 <b>Register</b>\n\nWhat's your <b>name</b>?")


async def handle_forgot_password(update: Update) -> None:
    user_id = update.effective_user.id
    if await is_logged_in(user_id):
        await update.message.reply_text(
            "⚠️ You're already logged in. Use /logout first if you want to reset your password.",
            parse_mode=ParseMode.HTML,
            reply_markup=main_menu_keyboard(),
        )
        return
    await token_store.save_state(user_id, {"awaiting": "forgot_email"})
    await send(update, "🔐 <b>Forgot Password</b>\n\nEnter your <b>email address</b> and we'll send a reset code:")


async def handle_logout(update: Update) -> None:
    user_id = update.effective_user.id
    await token_store.clear_tokens(user_id)
    await token_store.clear_state(user_id)
    await token_store.clear_active_session(user_id)
    await update.message.reply_text(
        "👋 You've been logged out. See you next time!",
        parse_mode=ParseMode.HTML,
        reply_markup=guest_keyboard(),
    )


# ──────────────────────────────────────────────
# Register steps
# ──────────────────────────────────────────────

async def step_register_name(update: Update, state: dict) -> None:
    name = update.message.text.strip()
    if not name:
        await send(update, "⚠️ Name cannot be empty. Please enter your <b>name</b>:")
        return
    user_id = update.effective_user.id
    state["name"] = name
    state["awaiting"] = "register_email"
    await token_store.save_state(user_id, state)
    await send(update, f"👍 Hi <b>{esc(name)}</b>! Now enter your <b>email address</b>:")


async def step_register_email(update: Update, state: dict) -> None:
    email = update.message.text.strip()
    if not email or "@" not in email:
        await send(update, "⚠️ Please enter a valid <b>email address</b>:")
        return
    user_id = update.effective_user.id
    state["email"] = email
    state["awaiting"] = "register_password"
    await token_store.save_state(user_id, state)
    await send(update, "🔒 Choose a <b>password</b> (minimum 8 characters):")


async def step_register_password(update: Update, state: dict) -> None:
    password = update.message.text.strip()
    user_id = update.effective_user.id
    if len(password) < 8:
        await send(update, "⚠️ Password must be at least <b>8 characters</b>. Please try again:")
        return
    async with typing_action(_bot, update.message.chat_id):
        try:
            await lux.register(state.get("name", ""), state.get("email", ""), password)
            state["awaiting"] = "verify_email_code"
            await token_store.save_state(user_id, state)
            await send(
                update,
                "📧 <b>Verification email sent!</b>\n\n"
                f"Check your inbox at <b>{esc(state.get('email', ''))}</b> and enter the code below:",
            )
        except LuxApiError as exc:
            await send_error(update, exc.message)
            await token_store.clear_state(user_id)


async def step_verify_email_code(update: Update, state: dict) -> None:
    code = update.message.text.strip()
    email = state.get("email", "")
    user_id = update.effective_user.id
    async with typing_action(_bot, update.message.chat_id):
        try:
            token_data = await lux.verify_email(email, code)
            await token_store.save_tokens(user_id, token_data["access_token"], token_data["refresh_token"])
            await token_store.clear_state(user_id)
            user_name = esc(token_data.get("user", {}).get("name", ""))
            await update.message.reply_text(
                f"✅ <b>Registered and logged in!</b> Welcome, <b>{user_name}</b>!\n\n"
                "Send me a message to start chatting with Lux AI.",
                parse_mode=ParseMode.HTML,
                reply_markup=main_menu_keyboard(),
            )
        except LuxApiError as exc:
            await send_error(update, exc.message)
            await update.message.reply_text(
                "Want me to resend the verification code?",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔄 Resend code", callback_data="action_resend_code"),
                ]]),
            )


# ──────────────────────────────────────────────
# Login steps
# ──────────────────────────────────────────────

async def step_login_email(update: Update, state: dict) -> None:
    email = update.message.text.strip()
    if not email or "@" not in email:
        await send(update, "⚠️ Please enter a valid <b>email address</b>:")
        return
    user_id = update.effective_user.id
    state["email"] = email
    state["awaiting"] = "login_password"
    await token_store.save_state(user_id, state)
    await send(update, "🔒 Enter your <b>password</b>:")


async def step_login_password(update: Update, state: dict) -> None:
    password = update.message.text.strip()
    email = state.get("email", "")
    user_id = update.effective_user.id
    async with typing_action(_bot, update.message.chat_id):
        try:
            token_data = await lux.login(email, password)
            await token_store.save_tokens(user_id, token_data["access_token"], token_data["refresh_token"])
            await token_store.clear_state(user_id)
            user_name = esc(token_data.get("user", {}).get("name", ""))
            await update.message.reply_text(
                f"✅ <b>Logged in!</b> Welcome back, <b>{user_name}</b>!\n\n"
                "Send me a message to chat with Lux AI.",
                parse_mode=ParseMode.HTML,
                reply_markup=main_menu_keyboard(),
            )
        except LuxApiError as exc:
            await send_error(update, exc.message)
            await update.message.reply_text(
                "Try again or use the options below:",
                reply_markup=login_keyboard(),
            )
            await token_store.clear_state(user_id)


# ──────────────────────────────────────────────
# Forgot / reset password steps
# ──────────────────────────────────────────────

async def step_forgot_email(update: Update, state: dict) -> None:
    email = update.message.text.strip()
    if not email or "@" not in email:
        await send(update, "⚠️ Please enter a valid <b>email address</b>:")
        return
    user_id = update.effective_user.id
    try:
        await lux.forgot_password(email)
        state["email"] = email
        state["awaiting"] = "reset_code"
        await token_store.save_state(user_id, state)
        await send(update, f"📧 Reset code sent to <b>{esc(email)}</b>.\n\nEnter the code:")
    except LuxApiError as exc:
        await send_error(update, exc.message)
        await token_store.clear_state(user_id)


async def step_reset_code(update: Update, state: dict) -> None:
    user_id = update.effective_user.id
    state["reset_code"] = update.message.text.strip()
    state["awaiting"] = "reset_new_password"
    await token_store.save_state(user_id, state)
    await send(update, "🔒 Enter your <b>new password</b> (minimum 8 characters):")


async def step_reset_new_password(update: Update, state: dict) -> None:
    new_password = update.message.text.strip()
    user_id = update.effective_user.id
    if len(new_password) < 8:
        await send(update, "⚠️ Password must be at least <b>8 characters</b>. Try again:")
        return
    try:
        await lux.reset_password(state.get("email", ""), state.get("reset_code", ""), new_password)
        await token_store.clear_state(user_id)
        await update.message.reply_text(
            "✅ <b>Password reset successfully!</b>\n\nYou can now sign in.",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔑 Login", callback_data="action_login"),
            ]]),
        )
    except LuxApiError as exc:
        await send_error(update, exc.message)
        await token_store.clear_state(user_id)


# ──────────────────────────────────────────────
# Callbacks
# ──────────────────────────────────────────────

async def cb_login(query, user_id: int) -> None:
    if await is_logged_in(user_id):
        await query.edit_message_text(
            "✅ You're already logged in.",
            parse_mode=ParseMode.HTML,
            reply_markup=main_menu_keyboard(),
        )
        return
    await token_store.save_state(user_id, {"awaiting": "login_email"})
    await query.edit_message_text(
        "🔑 <b>Login</b>\n\nPlease send your <b>email address</b>:",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔐 Forgot Password?", callback_data="action_forgot_password"),
        ]]),
    )


async def cb_register(query, user_id: int) -> None:
    if await is_logged_in(user_id):
        await query.edit_message_text(
            "✅ You already have an active session.",
            parse_mode=ParseMode.HTML,
            reply_markup=main_menu_keyboard(),
        )
        return
    await token_store.save_state(user_id, {"awaiting": "register_name"})
    await query.edit_message_text(
        "📝 <b>Register</b>\n\nWhat's your <b>name</b>?",
        parse_mode=ParseMode.HTML,
    )


async def cb_logout(query, user_id: int) -> None:
    await token_store.clear_tokens(user_id)
    await token_store.clear_state(user_id)
    await token_store.clear_active_session(user_id)
    await query.edit_message_text(
        "👋 You've been logged out. See you next time!",
        parse_mode=ParseMode.HTML,
        reply_markup=guest_keyboard(),
    )


async def cb_forgot_password(query, user_id: int) -> None:
    await token_store.save_state(user_id, {"awaiting": "forgot_email"})
    await query.edit_message_text(
        "🔐 <b>Forgot Password</b>\n\nEnter your <b>email address</b>:",
        parse_mode=ParseMode.HTML,
    )


async def cb_resend_code(query, user_id: int) -> None:
    state = await token_store.get_state(user_id)
    email = (state or {}).get("email", "")
    if not email:
        await query.edit_message_text(
            "⚠️ Could not find your email. Please /register again.",
            reply_markup=guest_keyboard(),
        )
        return
    try:
        await lux.resend_verification_code(email)
        await query.edit_message_text(
            f"📧 Verification code resent to <b>{esc(email)}</b>.\n\nEnter the code when you receive it.",
            parse_mode=ParseMode.HTML,
        )
    except LuxApiError as exc:
        await query.edit_message_text(f"❌ {esc(exc.message)}")
