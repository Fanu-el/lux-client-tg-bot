"""Main message router and callback dispatcher."""
import logging

from telegram import Update
from telegram.constants import ParseMode

from app.services import token_store
from app.handlers.common import esc, is_logged_in, guest_keyboard, main_menu_keyboard
from app.handlers import auth, chat, profile, llm

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# /start and /menu and /help (no feature module owns these)
# ──────────────────────────────────────────────

async def handle_start(update: Update) -> None:
    user_id = update.effective_user.id
    first_name = esc(update.effective_user.first_name or "there")
    if await is_logged_in(user_id):
        await update.message.reply_text(
            f"👋 Welcome back, <b>{first_name}</b>!\n\n"
            "I'm <b>Lux AI</b> — just send me a message to start chatting.\n\n"
            "What would you like to do?",
            parse_mode=ParseMode.HTML,
            reply_markup=main_menu_keyboard(),
        )
    else:
        await update.message.reply_text(
            f"👋 Hello, <b>{first_name}</b>! Welcome to <b>Lux AI</b>.\n\n"
            "Chat with an AI assistant right here in Telegram.\n\n"
            "Please log in or create an account to get started.",
            parse_mode=ParseMode.HTML,
            reply_markup=guest_keyboard(),
        )


async def handle_menu(update: Update) -> None:
    user_id = update.effective_user.id
    logged_in = await is_logged_in(user_id)
    await update.message.reply_text(
        "🏠 <b>Main Menu</b>\n\nWhat would you like to do?" if logged_in
        else "🏠 <b>Main Menu</b>\n\nYou're not logged in yet.",
        parse_mode=ParseMode.HTML,
        reply_markup=main_menu_keyboard() if logged_in else guest_keyboard(),
    )


async def handle_help(update: Update) -> None:
    logged_in = await is_logged_in(update.effective_user.id)
    await update.message.reply_text(
        "<b>📖 Lux AI Bot — Help</b>\n\n"
        "<b>Account</b>\n"
        "/register — Create a new account\n"
        "/login — Sign in to your account\n"
        "/forgotpassword — Reset your password\n"
        "/logout — Sign out\n"
        "/me — View your profile\n"
        "/editprofile — Edit your display name\n\n"
        "<b>Chat</b>\n"
        "Just send a message → Lux AI replies\n"
        "/newchat — Start a new chat session\n"
        "/chats — List & switch between chats\n"
        "/renamechat — Rename the active chat\n"
        "/deletechat — Delete a chat session\n\n"
        "<b>AI</b>\n"
        "/model — Select AI model\n\n"
        "<b>Other</b>\n"
        "/menu — Show main menu\n"
        "/start — Welcome screen\n"
        "/help — Show this message",
        parse_mode=ParseMode.HTML,
        reply_markup=main_menu_keyboard() if logged_in else guest_keyboard(),
    )


# ──────────────────────────────────────────────
# State machine dispatcher
# ──────────────────────────────────────────────

async def _handle_step(update: Update, state: dict) -> None:
    awaiting = state.get("awaiting", "")
    dispatch = {
        "register_name":     auth.step_register_name,
        "register_email":    auth.step_register_email,
        "register_password": auth.step_register_password,
        "verify_email_code": auth.step_verify_email_code,
        "login_email":       auth.step_login_email,
        "login_password":    auth.step_login_password,
        "forgot_email":      auth.step_forgot_email,
        "reset_code":        auth.step_reset_code,
        "reset_new_password":auth.step_reset_new_password,
        "edit_profile_name": profile.step_edit_profile_name,
        "rename_chat":       chat.step_rename_chat,
    }
    handler = dispatch.get(awaiting)
    if handler:
        await handler(update, state)
    else:
        await token_store.clear_state(update.effective_user.id)
        await chat.handle_chat_message(update)


async def _handle_chat_message_compat(update):
    """Compat alias used by the services/handlers shim."""
    await chat.handle_chat_message(update)


async def handle_message(update: Update) -> None:
    if not update.message or not update.message.text:
        return

    text = update.message.text
    user_id = update.effective_user.id

    if text.startswith("/"):
        cmd = text.split()[0].lstrip("/").lower().split("@")[0]
        commands = {
            "start":       handle_start,
            "menu":        handle_menu,
            "help":        handle_help,
            "login":       auth.handle_login,
            "register":    auth.handle_register,
            "logout":      auth.handle_logout,
            "forgotpassword": auth.handle_forgot_password,
            "me":          profile.handle_me,
            "editprofile": profile.handle_edit_profile,
            "newchat":     chat.handle_new_chat,
            "chats":       chat.handle_list_chats,
            "deletechat":  chat.handle_delete_chat,
            "renamechat":  chat.handle_rename_chat,
            "model":       llm.handle_model,
        }
        handler = commands.get(cmd)
        if handler:
            await handler(update)
        else:
            logged_in = await is_logged_in(user_id)
            await update.message.reply_text(
                "❓ Unknown command. Use /help to see available commands.",
                parse_mode=ParseMode.HTML,
                reply_markup=main_menu_keyboard() if logged_in else guest_keyboard(),
            )
        return

    state = await token_store.get_state(user_id)
    if state and state.get("awaiting"):
        await _handle_step(update, state)
        return

    await chat.handle_chat_message(update)


# ──────────────────────────────────────────────
# Callback query entry point
# ──────────────────────────────────────────────

async def handle_callback_query(update: Update) -> None:
    query = update.callback_query
    user_id = query.from_user.id

    try:
        await query.answer()
    except Exception:
        logger.debug("Could not answer callback query (possibly expired)")

    data = query.data or ""

    # ── Navigation ──
    if data == "action_menu":
        logged_in = await is_logged_in(user_id)
        await query.edit_message_text(
            "🏠 <b>Main Menu</b>\n\nWhat would you like to do?" if logged_in
            else "🏠 <b>Main Menu</b>\n\nYou're not logged in.",
            parse_mode=ParseMode.HTML,
            reply_markup=main_menu_keyboard() if logged_in else guest_keyboard(),
        )
        return

    # ── Auth ──
    if data == "action_login":
        await auth.cb_login(query, user_id); return
    if data == "action_register":
        await auth.cb_register(query, user_id); return
    if data == "action_logout":
        await auth.cb_logout(query, user_id); return
    if data == "action_forgot_password":
        await auth.cb_forgot_password(query, user_id); return
    if data == "action_resend_code":
        await auth.cb_resend_code(query, user_id); return

    # ── Profile ──
    if data == "action_me":
        await profile.cb_me(query, user_id); return
    if data == "action_edit_profile":
        await profile.cb_edit_profile(query, user_id); return

    # ── Chat ──
    if data == "action_newchat":
        await chat.cb_new_chat(query, user_id); return
    if data == "action_chats":
        await chat.cb_list_chats(query, user_id); return
    if data == "action_renamechat":
        await chat.cb_rename_chat(query, user_id); return
    if data.startswith("activate_chat:"):
        await chat.cb_activate_chat(query, user_id, data[len("activate_chat:"):])
        return
    if data.startswith("delete_chat:"):
        await chat.cb_delete_chat(query, user_id, data[len("delete_chat:"):])
        return

    # ── LLM ──
    if data == "action_model":
        await llm.cb_model(query, user_id); return
    if data.startswith("set_model:"):
        await llm.cb_set_model(query, user_id, data[len("set_model:"):])
        return

    logger.warning("Unhandled callback_data: %s", data)
    await query.answer("Unknown action.")
