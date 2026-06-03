"""Chat handlers: /newchat, /chats, /deletechat, /renamechat and all chat flows."""
import logging

from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton, Bot
from telegram.constants import ParseMode

from app.services.lux_client import LuxApiError
from app.services import token_store
from app.handlers.common import (
    esc, send, send_error,
    is_logged_in,
    guest_keyboard, main_menu_keyboard, back_to_menu_keyboard,
)
from app.handlers.loaders import ThinkingMessage, typing_action

logger = logging.getLogger(__name__)

lux = None  # type: ignore[assignment]
_bot: Bot | None = None  # injected alongside lux


# ──────────────────────────────────────────────
# Commands
# ──────────────────────────────────────────────

async def handle_new_chat(update: Update) -> None:
    user_id = update.effective_user.id
    if not await is_logged_in(user_id):
        await update.message.reply_text(
            "⚠️ You're not logged in.",
            parse_mode=ParseMode.HTML,
            reply_markup=guest_keyboard(),
        )
        return
    try:
        session = await lux.create_chat(user_id)
        await token_store.save_active_session(user_id, session["id"])
        await update.message.reply_text(
            f"✅ New chat started: <b>{esc(session.get('title', 'New Chat'))}</b>\n\nSend a message to begin!",
            parse_mode=ParseMode.HTML,
            reply_markup=back_to_menu_keyboard(),
        )
    except LuxApiError as exc:
        await send_error(update, exc.message)


async def handle_list_chats(update: Update) -> None:
    user_id = update.effective_user.id
    if not await is_logged_in(user_id):
        await update.message.reply_text(
            "⚠️ You're not logged in.",
            parse_mode=ParseMode.HTML,
            reply_markup=guest_keyboard(),
        )
        return
    try:
        chats = await lux.list_chats(user_id)
        if not chats:
            await update.message.reply_text(
                "💬 You have no chat sessions yet.",
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("💬 Start New Chat", callback_data="action_newchat")],
                    [InlineKeyboardButton("🏠 Main Menu", callback_data="action_menu")],
                ]),
            )
            return
        active_id = await token_store.get_active_session(user_id)
        rows = _chat_rows(chats, active_id)
        rows.append([InlineKeyboardButton("🏠 Main Menu", callback_data="action_menu")])
        await update.message.reply_text(
            "💬 <b>Your chats</b> — tap one to make it active:",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(rows),
        )
    except LuxApiError as exc:
        await send_error(update, exc.message)


async def handle_delete_chat(update: Update) -> None:
    user_id = update.effective_user.id
    if not await is_logged_in(user_id):
        await update.message.reply_text(
            "⚠️ You're not logged in.",
            parse_mode=ParseMode.HTML,
            reply_markup=guest_keyboard(),
        )
        return
    try:
        chats = await lux.list_chats(user_id)
        if not chats:
            await update.message.reply_text(
                "💬 You have no chat sessions to delete.",
                parse_mode=ParseMode.HTML,
                reply_markup=back_to_menu_keyboard(),
            )
            return
        rows = [
            [InlineKeyboardButton(
                f"🗑 {chat.get('title', 'Untitled')[:30]}",
                callback_data=f"delete_chat:{chat['id']}",
            )]
            for chat in chats[:10]
        ]
        rows.append([InlineKeyboardButton("🏠 Main Menu", callback_data="action_menu")])
        await update.message.reply_text(
            "🗑 <b>Delete a chat</b> — tap the one you want to remove:",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(rows),
        )
    except LuxApiError as exc:
        await send_error(update, exc.message)


async def handle_rename_chat(update: Update) -> None:
    user_id = update.effective_user.id
    if not await is_logged_in(user_id):
        await update.message.reply_text(
            "⚠️ You're not logged in.",
            parse_mode=ParseMode.HTML,
            reply_markup=guest_keyboard(),
        )
        return
    session_id = await token_store.get_active_session(user_id)
    if not session_id:
        await update.message.reply_text(
            "⚠️ No active chat. Use /newchat or /chats to select one first.",
            parse_mode=ParseMode.HTML,
            reply_markup=main_menu_keyboard(),
        )
        return
    await token_store.save_state(user_id, {"awaiting": "rename_chat", "session_id": session_id})
    await send(update, "✏️ <b>Rename Chat</b>\n\nEnter a new <b>title</b> for this chat:")


# ──────────────────────────────────────────────
# Chat message flow
# ──────────────────────────────────────────────

async def handle_chat_message(update: Update) -> None:
    user_id = update.effective_user.id
    content = update.message.text.strip()
    if not content:
        return

    if not await is_logged_in(user_id):
        await update.message.reply_text(
            "⚠️ You need to be logged in to chat.",
            parse_mode=ParseMode.HTML,
            reply_markup=guest_keyboard(),
        )
        return

    session_id = await token_store.get_active_session(user_id)
    if not session_id:
        try:
            session = await lux.create_chat(user_id)
            session_id = session["id"]
            await token_store.save_active_session(user_id, session_id)
        except LuxApiError as exc:
            await send_error(update, exc.message)
            return

    # Send animated thinking placeholder and keep it updating while waiting
    thinking = await ThinkingMessage.send(update.message)

    try:
        llm_model = await token_store.get_llm_model(user_id)
        result = await lux.send_message(user_id, session_id, content, llm_model=llm_model)
        # Pass raw markdown — ThinkingMessage.finish converts it to MarkdownV2
        await thinking.finish(result["assistant_message"]["content"])
    except LuxApiError as exc:
        if "not found" in exc.message.lower() or "session" in exc.message.lower():
            await token_store.clear_active_session(user_id)
        await thinking.error(exc.message)


# ──────────────────────────────────────────────
# Steps
# ──────────────────────────────────────────────

async def step_rename_chat(update: Update, state: dict) -> None:
    title = update.message.text.strip()
    user_id = update.effective_user.id
    session_id = state.get("session_id", "")
    if not title:
        await send(update, "⚠️ Title cannot be empty. Enter a new <b>title</b>:")
        return
    if not session_id:
        await send(update, "⚠️ Session not found. Use /chats to select a chat first.")
        await token_store.clear_state(user_id)
        return
    try:
        chat = await lux.rename_chat(user_id, session_id, title)
        await token_store.clear_state(user_id)
        await update.message.reply_text(
            f"✅ Chat renamed to <b>{esc(chat.get('title', title))}</b>.",
            parse_mode=ParseMode.HTML,
            reply_markup=back_to_menu_keyboard(),
        )
    except LuxApiError as exc:
        await send_error(update, exc.message)
        await token_store.clear_state(user_id)


# ──────────────────────────────────────────────
# Callbacks
# ──────────────────────────────────────────────

async def cb_new_chat(query, user_id: int) -> None:
    if not await is_logged_in(user_id):
        await query.edit_message_text("⚠️ You're not logged in.", parse_mode=ParseMode.HTML, reply_markup=guest_keyboard())
        return
    try:
        session = await lux.create_chat(user_id)
        await token_store.save_active_session(user_id, session["id"])
        await query.edit_message_text(
            f"✅ New chat started: <b>{esc(session.get('title', 'New Chat'))}</b>\n\nSend a message to begin!",
            parse_mode=ParseMode.HTML,
            reply_markup=back_to_menu_keyboard(),
        )
    except LuxApiError as exc:
        await query.edit_message_text(f"❌ {esc(exc.message)}")


async def cb_list_chats(query, user_id: int) -> None:
    if not await is_logged_in(user_id):
        await query.edit_message_text("⚠️ You're not logged in.", parse_mode=ParseMode.HTML, reply_markup=guest_keyboard())
        return
    try:
        chats = await lux.list_chats(user_id)
        if not chats:
            await query.edit_message_text(
                "💬 You have no chat sessions yet.",
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("💬 Start New Chat", callback_data="action_newchat")],
                    [InlineKeyboardButton("🏠 Main Menu", callback_data="action_menu")],
                ]),
            )
            return
        active_id = await token_store.get_active_session(user_id)
        rows = _chat_rows(chats, active_id)
        rows.append([InlineKeyboardButton("🏠 Main Menu", callback_data="action_menu")])
        await query.edit_message_text(
            "💬 <b>Your chats</b> — tap one to make it active:",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(rows),
        )
    except LuxApiError as exc:
        await query.edit_message_text(f"❌ {esc(exc.message)}")


async def cb_activate_chat(query, user_id: int, session_id: str) -> None:
    await token_store.save_active_session(user_id, session_id)
    try:
        chats = await lux.list_chats(user_id)
        title = next((c.get("title", "Untitled") for c in chats if c["id"] == session_id), "Selected chat")
        await query.edit_message_text(
            f"✅ <b>{esc(title)}</b> is now your active chat.\n\nSend a message to continue!",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✏️ Rename", callback_data="action_renamechat")],
                [InlineKeyboardButton("🏠 Main Menu", callback_data="action_menu")],
            ]),
        )
    except LuxApiError as exc:
        await query.edit_message_text(f"❌ {esc(exc.message)}")


async def cb_delete_chat(query, user_id: int, session_id: str) -> None:
    try:
        await lux.delete_chat(user_id, session_id)
        if await token_store.get_active_session(user_id) == session_id:
            await token_store.clear_active_session(user_id)
        await query.edit_message_text(
            "🗑 Chat deleted successfully.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📂 My Chats", callback_data="action_chats")],
                [InlineKeyboardButton("🏠 Main Menu", callback_data="action_menu")],
            ]),
        )
    except LuxApiError as exc:
        await query.edit_message_text(f"❌ {esc(exc.message)}")


async def cb_rename_chat(query, user_id: int) -> None:
    session_id = await token_store.get_active_session(user_id)
    if not session_id:
        await query.edit_message_text(
            "⚠️ No active chat. Use /chats to select one first.",
            parse_mode=ParseMode.HTML,
            reply_markup=main_menu_keyboard(),
        )
        return
    await token_store.save_state(user_id, {"awaiting": "rename_chat", "session_id": session_id})
    await query.edit_message_text(
        "✏️ <b>Rename Chat</b>\n\nEnter a new <b>title</b> for this chat:",
        parse_mode=ParseMode.HTML,
    )


# ──────────────────────────────────────────────
# Internal helper
# ──────────────────────────────────────────────

def _chat_rows(chats: list, active_id: str | None) -> list:
    rows = []
    for chat in chats[:10]:
        cid = chat["id"]
        title = chat.get("title", "Untitled")[:30]
        marker = "✅ " if cid == active_id else ""
        rows.append([InlineKeyboardButton(f"{marker}{title}", callback_data=f"activate_chat:{cid}")])
    return rows
