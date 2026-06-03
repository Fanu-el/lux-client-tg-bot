"""All Telegram message, command, and callback-query handlers."""
import logging
from html import escape

from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.constants import ParseMode

from app.settings import settings
from app.services.lux_client import LuxClient, LuxApiError
from app.services import token_store

logger = logging.getLogger(__name__)
lux = LuxClient(base_url=settings.lux_api_base_url)


# ──────────────────────────────────────────────
# Small helpers
# ──────────────────────────────────────────────

def _esc(text: str) -> str:
    """HTML-escape a string for safe use in Telegram HTML messages."""
    return escape(str(text))


async def _send(update: Update, text: str, **kwargs) -> None:
    """Reply using HTML parse mode."""
    await update.message.reply_text(text, parse_mode=ParseMode.HTML, **kwargs)


async def _send_error(update: Update, message: str) -> None:
    await _send(update, f"❌ {_esc(message)}")


async def _is_logged_in(user_id: int) -> bool:
    tokens = await token_store.get_tokens(user_id)
    return tokens is not None


# ──────────────────────────────────────────────
# /start
# ──────────────────────────────────────────────

async def handle_start(update: Update) -> None:
    user_id = update.effective_user.id
    first_name = _esc(update.effective_user.first_name or "there")

    if await _is_logged_in(user_id):
        await _send(
            update,
            f"👋 Welcome back, <b>{first_name}</b>!\n\n"
            "Just send me a message and I'll chat with Lux AI.\n\n"
            "<b>Commands:</b>\n"
            "/newchat — Start a fresh chat\n"
            "/chats — Browse your chats\n"
            "/deletechat — Delete a chat\n"
            "/me — Your profile\n"
            "/logout — Sign out\n"
            "/help — All commands",
        )
    else:
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("🔑 Login", callback_data="action_login"),
                InlineKeyboardButton("📝 Register", callback_data="action_register"),
            ]
        ])
        await update.message.reply_text(
            f"👋 Hello, <b>{first_name}</b>! Welcome to <b>Lux AI</b> bot.\n\n"
            "Chat with the Lux AI assistant right here in Telegram.\n\n"
            "Please log in or create an account to get started.",
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
        )


# ──────────────────────────────────────────────
# /help
# ──────────────────────────────────────────────

async def handle_help(update: Update) -> None:
    await _send(
        update,
        "<b>📖 Lux AI Bot — Commands</b>\n\n"
        "<b>Account</b>\n"
        "/register — Create a new account\n"
        "/login — Sign in to your account\n"
        "/logout — Sign out\n"
        "/me — View your profile\n\n"
        "<b>Chat</b>\n"
        "Just send a message → Lux AI replies\n"
        "/newchat — Start a new chat session\n"
        "/chats — List & switch between chats\n"
        "/deletechat — Delete a chat session\n\n"
        "<b>Other</b>\n"
        "/start — Welcome screen\n"
        "/help — Show this message",
    )


# ──────────────────────────────────────────────
# /login  (multi-step)
# ──────────────────────────────────────────────

async def handle_login(update: Update) -> None:
    user_id = update.effective_user.id
    await token_store.save_state(user_id, {"awaiting": "login_email"})
    await _send(update, "🔑 <b>Login</b>\n\nPlease enter your <b>email address</b>:")


# ──────────────────────────────────────────────
# /register  (multi-step)
# ──────────────────────────────────────────────

async def handle_register(update: Update) -> None:
    user_id = update.effective_user.id
    await token_store.save_state(user_id, {"awaiting": "register_name"})
    await _send(update, "📝 <b>Register</b>\n\nWhat's your <b>name</b>?")


# ──────────────────────────────────────────────
# /logout
# ──────────────────────────────────────────────

async def handle_logout(update: Update) -> None:
    user_id = update.effective_user.id
    await token_store.clear_tokens(user_id)
    await token_store.clear_state(user_id)
    await token_store.clear_active_session(user_id)
    await _send(update, "👋 You've been logged out. See you next time!")


# ──────────────────────────────────────────────
# /me
# ──────────────────────────────────────────────

async def handle_me(update: Update) -> None:
    user_id = update.effective_user.id
    tokens = await token_store.get_tokens(user_id)
    if not tokens:
        await _send(update, "⚠️ You're not logged in. Use /login to sign in.")
        return
    try:
        user = await lux.get_me(tokens["access_token"])
        name = _esc(user.get("name", "—"))
        email = _esc(user.get("email", "—"))
        role = _esc(user.get("role", {}).get("name", "—") if isinstance(user.get("role"), dict) else user.get("role", "—"))
        await _send(
            update,
            f"👤 <b>Your Profile</b>\n\n"
            f"<b>Name:</b> {name}\n"
            f"<b>Email:</b> {email}\n"
            f"<b>Role:</b> {role}",
        )
    except LuxApiError as exc:
        await _send_error(update, exc.message)


# ──────────────────────────────────────────────
# /newchat
# ──────────────────────────────────────────────

async def handle_new_chat(update: Update) -> None:
    user_id = update.effective_user.id
    if not await _is_logged_in(user_id):
        await _send(update, "⚠️ You're not logged in. Use /login to sign in.")
        return
    try:
        session = await lux.create_chat(user_id)
        session_id = session["id"]
        title = _esc(session.get("title", "New Chat"))
        await token_store.save_active_session(user_id, session_id)
        await _send(update, f"✅ New chat started: <b>{title}</b>\n\nSend a message to begin!")
    except LuxApiError as exc:
        await _send_error(update, exc.message)


# ──────────────────────────────────────────────
# /chats
# ──────────────────────────────────────────────

async def handle_list_chats(update: Update) -> None:
    user_id = update.effective_user.id
    if not await _is_logged_in(user_id):
        await _send(update, "⚠️ You're not logged in. Use /login to sign in.")
        return
    try:
        chats = await lux.list_chats(user_id)
        if not chats:
            await _send(update, "💬 You have no chat sessions yet. Use /newchat to start one.")
            return
        active_id = await token_store.get_active_session(user_id)
        chats = chats[:10]
        rows = []
        for chat in chats:
            cid = chat["id"]
            title = chat.get("title", "Untitled")[:30]
            marker = "✅ " if cid == active_id else ""
            rows.append([InlineKeyboardButton(
                f"{marker}{title}",
                callback_data=f"activate_chat:{cid}",
            )])
        keyboard = InlineKeyboardMarkup(rows)
        await update.message.reply_text(
            "💬 <b>Your chats</b> — tap one to make it active:",
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
        )
    except LuxApiError as exc:
        await _send_error(update, exc.message)


# ──────────────────────────────────────────────
# /deletechat
# ──────────────────────────────────────────────

async def handle_delete_chat(update: Update) -> None:
    user_id = update.effective_user.id
    if not await _is_logged_in(user_id):
        await _send(update, "⚠️ You're not logged in. Use /login to sign in.")
        return
    try:
        chats = await lux.list_chats(user_id)
        if not chats:
            await _send(update, "💬 You have no chat sessions to delete.")
            return
        rows = []
        for chat in chats[:10]:
            cid = chat["id"]
            title = chat.get("title", "Untitled")[:30]
            rows.append([InlineKeyboardButton(
                f"🗑 {title}",
                callback_data=f"delete_chat:{cid}",
            )])
        keyboard = InlineKeyboardMarkup(rows)
        await update.message.reply_text(
            "🗑 <b>Delete a chat</b> — tap the one you want to remove:",
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
        )
    except LuxApiError as exc:
        await _send_error(update, exc.message)


# ──────────────────────────────────────────────
# Step dispatcher — routes state-machine steps
# ──────────────────────────────────────────────

async def _handle_step(update: Update, state: dict) -> None:
    """Dispatch to the appropriate multi-step handler based on ``state['awaiting']``."""
    awaiting = state.get("awaiting", "")

    if awaiting == "register_name":
        await _step_register_name(update, state)
    elif awaiting == "register_email":
        await _step_register_email(update, state)
    elif awaiting == "register_password":
        await _step_register_password(update, state)
    elif awaiting == "verify_email_code":
        await _step_verify_email_code(update, state)
    elif awaiting == "login_email":
        await _step_login_email(update, state)
    elif awaiting == "login_password":
        await _step_login_password(update, state)
    elif awaiting == "forgot_email":
        await _step_forgot_email(update, state)
    elif awaiting == "reset_code":
        await _step_reset_code(update, state)
    elif awaiting == "reset_new_password":
        await _step_reset_new_password(update, state)
    else:
        # Unknown state — clear it and fall through to chat
        await token_store.clear_state(update.effective_user.id)
        await _handle_chat_message(update)


# ──────────────────────────────────────────────
# Register steps
# ──────────────────────────────────────────────

async def _step_register_name(update: Update, state: dict) -> None:
    name = update.message.text.strip()
    if not name:
        await _send(update, "⚠️ Name cannot be empty. Please enter your <b>name</b>:")
        return
    user_id = update.effective_user.id
    state["name"] = name
    state["awaiting"] = "register_email"
    await token_store.save_state(user_id, state)
    await _send(update, f"👍 Hi <b>{_esc(name)}</b>! Now enter your <b>email address</b>:")


async def _step_register_email(update: Update, state: dict) -> None:
    email = update.message.text.strip()
    if not email or "@" not in email:
        await _send(update, "⚠️ Please enter a valid <b>email address</b>:")
        return
    user_id = update.effective_user.id
    state["email"] = email
    state["awaiting"] = "register_password"
    await token_store.save_state(user_id, state)
    await _send(update, "🔒 Choose a <b>password</b> (minimum 8 characters):")


async def _step_register_password(update: Update, state: dict) -> None:
    password = update.message.text.strip()
    user_id = update.effective_user.id
    if len(password) < 8:
        await _send(update, "⚠️ Password must be at least <b>8 characters</b>. Please try again:")
        return
    name = state.get("name", "")
    email = state.get("email", "")
    try:
        await lux.register(name, email, password)
        state["awaiting"] = "verify_email_code"
        await token_store.save_state(user_id, state)
        await _send(
            update,
            "📧 <b>Verification email sent!</b>\n\n"
            f"Check your inbox at <b>{_esc(email)}</b> for the code and enter it below:",
        )
    except LuxApiError as exc:
        await _send_error(update, exc.message)
        await token_store.clear_state(user_id)


async def _step_verify_email_code(update: Update, state: dict) -> None:
    code = update.message.text.strip()
    email = state.get("email", "")
    user_id = update.effective_user.id
    try:
        token_data = await lux.verify_email(email, code)
        await token_store.save_tokens(user_id, token_data["access_token"], token_data["refresh_token"])
        await token_store.clear_state(user_id)
        user_name = _esc(token_data.get("user", {}).get("name", ""))
        await _send(
            update,
            f"✅ <b>Registered and logged in!</b> Welcome, <b>{user_name}</b>!\n\n"
            "Send me a message to start chatting with Lux AI.",
        )
    except LuxApiError as exc:
        await _send_error(update, exc.message)
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("🔄 Resend code", callback_data="action_resend_code"),
        ]])
        await update.message.reply_text(
            "Want me to resend the verification code?",
            reply_markup=keyboard,
        )


# ──────────────────────────────────────────────
# Login steps
# ──────────────────────────────────────────────

async def _step_login_email(update: Update, state: dict) -> None:
    email = update.message.text.strip()
    if not email or "@" not in email:
        await _send(update, "⚠️ Please enter a valid <b>email address</b>:")
        return
    user_id = update.effective_user.id
    state["email"] = email
    state["awaiting"] = "login_password"
    await token_store.save_state(user_id, state)
    await _send(update, "🔒 Enter your <b>password</b>:")


async def _step_login_password(update: Update, state: dict) -> None:
    password = update.message.text.strip()
    email = state.get("email", "")
    user_id = update.effective_user.id
    try:
        token_data = await lux.login(email, password)
        await token_store.save_tokens(user_id, token_data["access_token"], token_data["refresh_token"])
        await token_store.clear_state(user_id)
        user_name = _esc(token_data.get("user", {}).get("name", ""))
        await _send(
            update,
            f"✅ <b>Logged in!</b> Welcome back, <b>{user_name}</b>!\n\n"
            "Send me a message to chat with Lux AI.",
        )
    except LuxApiError as exc:
        await _send_error(update, exc.message)
        await token_store.clear_state(user_id)


# ──────────────────────────────────────────────
# Forgot/reset password steps
# ──────────────────────────────────────────────

async def _step_forgot_email(update: Update, state: dict) -> None:
    email = update.message.text.strip()
    if not email or "@" not in email:
        await _send(update, "⚠️ Please enter a valid <b>email address</b>:")
        return
    user_id = update.effective_user.id
    try:
        await lux.forgot_password(email)
        state["email"] = email
        state["awaiting"] = "reset_code"
        await token_store.save_state(user_id, state)
        await _send(
            update,
            f"📧 Password reset code sent to <b>{_esc(email)}</b>.\n\nEnter the code:",
        )
    except LuxApiError as exc:
        await _send_error(update, exc.message)
        await token_store.clear_state(user_id)


async def _step_reset_code(update: Update, state: dict) -> None:
    code = update.message.text.strip()
    user_id = update.effective_user.id
    state["reset_code"] = code
    state["awaiting"] = "reset_new_password"
    await token_store.save_state(user_id, state)
    await _send(update, "🔒 Enter your <b>new password</b> (minimum 8 characters):")


async def _step_reset_new_password(update: Update, state: dict) -> None:
    new_password = update.message.text.strip()
    user_id = update.effective_user.id
    if len(new_password) < 8:
        await _send(update, "⚠️ Password must be at least <b>8 characters</b>. Try again:")
        return
    email = state.get("email", "")
    code = state.get("reset_code", "")
    try:
        await lux.reset_password(email, code, new_password)
        await token_store.clear_state(user_id)
        await _send(
            update,
            "✅ <b>Password reset successfully!</b>\n\nUse /login to sign in with your new password.",
        )
    except LuxApiError as exc:
        await _send_error(update, exc.message)
        await token_store.clear_state(user_id)


# ──────────────────────────────────────────────
# Chat message flow
# ──────────────────────────────────────────────

async def _handle_chat_message(update: Update) -> None:
    """Send the user's text to Lux AI and reply with the assistant response."""
    user_id = update.effective_user.id
    content = update.message.text.strip()
    if not content:
        return

    if not await _is_logged_in(user_id):
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("🔑 Login", callback_data="action_login"),
                InlineKeyboardButton("📝 Register", callback_data="action_register"),
            ]
        ])
        await update.message.reply_text(
            "⚠️ You need to be logged in to chat.\nPlease sign in or create an account.",
            reply_markup=keyboard,
        )
        return

    # Ensure there is an active session
    session_id = await token_store.get_active_session(user_id)
    if not session_id:
        try:
            session = await lux.create_chat(user_id)
            session_id = session["id"]
            await token_store.save_active_session(user_id, session_id)
        except LuxApiError as exc:
            await _send_error(update, exc.message)
            return

    # Show typing indicator
    await update.message.chat.send_action(action="typing")

    try:
        result = await lux.send_message(user_id, session_id, content)
        assistant_content = result["assistant_message"]["content"]
        await _send(update, _esc(assistant_content))
    except LuxApiError as exc:
        # If session is gone, clear it so next message creates a fresh one
        if "not found" in exc.message.lower() or "session" in exc.message.lower():
            await token_store.clear_active_session(user_id)
        await _send_error(update, exc.message)


# ──────────────────────────────────────────────
# Main message router
# ──────────────────────────────────────────────

async def handle_message(update: Update) -> None:
    """Entry point for all incoming messages (commands + plain text)."""
    if not update.message or not update.message.text:
        return

    text = update.message.text
    user_id = update.effective_user.id

    # ── Command dispatch ──
    if text.startswith("/"):
        cmd = text.split()[0].lstrip("/").lower().split("@")[0]
        if cmd == "start":
            await handle_start(update)
        elif cmd == "help":
            await handle_help(update)
        elif cmd == "login":
            await handle_login(update)
        elif cmd == "register":
            await handle_register(update)
        elif cmd == "logout":
            await handle_logout(update)
        elif cmd == "me":
            await handle_me(update)
        elif cmd == "newchat":
            await handle_new_chat(update)
        elif cmd == "chats":
            await handle_list_chats(update)
        elif cmd == "deletechat":
            await handle_delete_chat(update)
        else:
            await _send(update, "❓ Unknown command. Use /help to see available commands.")
        return

    # ── State machine ──
    state = await token_store.get_state(user_id)
    if state and state.get("awaiting"):
        await _handle_step(update, state)
        return

    # ── Plain chat message ──
    await _handle_chat_message(update)


# ──────────────────────────────────────────────
# Callback query handler
# ──────────────────────────────────────────────

async def handle_callback_query(update: Update) -> None:
    """Handle all inline keyboard button presses."""
    query = update.callback_query
    user_id = query.from_user.id

    try:
        await query.answer()
    except Exception:
        logger.debug("Could not answer callback query (possibly expired)")

    data = query.data or ""

    # ── activate_chat:<session_id> ──
    if data.startswith("activate_chat:"):
        session_id = data[len("activate_chat:"):]
        await token_store.save_active_session(user_id, session_id)
        try:
            chats = await lux.list_chats(user_id)
            title = next(
                (c.get("title", "Untitled") for c in chats if c["id"] == session_id),
                "Selected chat",
            )
            await query.edit_message_text(
                f"✅ <b>{_esc(title)}</b> is now your active chat.\n\nSend a message to continue!",
                parse_mode=ParseMode.HTML,
            )
        except LuxApiError as exc:
            await query.edit_message_text(f"❌ {_esc(exc.message)}")
        return

    # ── delete_chat:<session_id> ──
    if data.startswith("delete_chat:"):
        session_id = data[len("delete_chat:"):]
        try:
            await lux.delete_chat(user_id, session_id)
            # If the deleted session was active, clear it
            active = await token_store.get_active_session(user_id)
            if active == session_id:
                await token_store.clear_active_session(user_id)
            await query.edit_message_text("🗑 Chat deleted successfully.")
        except LuxApiError as exc:
            await query.edit_message_text(f"❌ {_esc(exc.message)}")
        return

    # ── action_login ──
    if data == "action_login":
        await token_store.save_state(user_id, {"awaiting": "login_email"})
        await query.edit_message_text(
            "🔑 <b>Login</b>\n\nPlease send your <b>email address</b>:",
            parse_mode=ParseMode.HTML,
        )
        return

    # ── action_register ──
    if data == "action_register":
        await token_store.save_state(user_id, {"awaiting": "register_name"})
        await query.edit_message_text(
            "📝 <b>Register</b>\n\nWhat's your <b>name</b>?",
            parse_mode=ParseMode.HTML,
        )
        return

    # ── action_resend_code ──
    if data == "action_resend_code":
        state = await token_store.get_state(user_id)
        email = (state or {}).get("email", "")
        if not email:
            await query.edit_message_text("⚠️ Could not find your email. Please /register again.")
            return
        try:
            await lux.resend_verification_code(email)
            await query.edit_message_text(
                f"📧 Verification code resent to <b>{_esc(email)}</b>.\n\nEnter the code when you receive it.",
                parse_mode=ParseMode.HTML,
            )
        except LuxApiError as exc:
            await query.edit_message_text(f"❌ {_esc(exc.message)}")
        return

    # ── Unhandled ──
    logger.warning("Unhandled callback_data: %s", data)
    await query.answer("Unknown action.")
