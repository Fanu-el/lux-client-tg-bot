"""LLM model selection handler: /model and its callback."""
import logging

from telegram import Update
from telegram.constants import ParseMode

from app.services import token_store
from app.handlers.common import (
    esc,
    is_logged_in,
    guest_keyboard, back_to_menu_keyboard,
    LLM_MODELS, MODEL_ID_TO_LABEL, model_keyboard,
)

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# Command
# ──────────────────────────────────────────────

async def handle_model(update: Update) -> None:
    user_id = update.effective_user.id
    if not await is_logged_in(user_id):
        await update.message.reply_text(
            "⚠️ You're not logged in.",
            parse_mode=ParseMode.HTML,
            reply_markup=guest_keyboard(),
        )
        return
    current = await token_store.get_llm_model(user_id)
    label = MODEL_ID_TO_LABEL.get(current, current)
    await update.message.reply_text(
        f"🤖 <b>Select AI Model</b>\n\nCurrent: <b>{esc(label)}</b>\n\nTap a model to switch:",
        parse_mode=ParseMode.HTML,
        reply_markup=model_keyboard(current),
    )


# ──────────────────────────────────────────────
# Callbacks
# ──────────────────────────────────────────────

async def cb_model(query, user_id: int) -> None:
    if not await is_logged_in(user_id):
        await query.edit_message_text("⚠️ You're not logged in.", parse_mode=ParseMode.HTML, reply_markup=guest_keyboard())
        return
    current = await token_store.get_llm_model(user_id)
    label = MODEL_ID_TO_LABEL.get(current, current)
    await query.edit_message_text(
        f"🤖 <b>Select AI Model</b>\n\nCurrent: <b>{esc(label)}</b>\n\nTap a model to switch:",
        parse_mode=ParseMode.HTML,
        reply_markup=model_keyboard(current),
    )


async def cb_set_model(query, user_id: int, model_id: str) -> None:
    valid_ids = {m["id"] for m in LLM_MODELS}
    if model_id not in valid_ids:
        await query.answer("Invalid model.")
        return
    await token_store.save_llm_model(user_id, model_id)
    label = MODEL_ID_TO_LABEL.get(model_id, model_id)
    await query.edit_message_text(
        f"✅ AI model set to <b>{esc(label)}</b>.\n\nAll your future messages will use this model.",
        parse_mode=ParseMode.HTML,
        reply_markup=back_to_menu_keyboard(),
    )
