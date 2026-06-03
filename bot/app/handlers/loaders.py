"""
Loading indicators for API calls.

Two strategies:
  - typing_action()      — shows the native "typing…" status in the chat header.
                           Lightweight, use for quick API calls (login, profile, etc.)
  - ThinkingMessage      — sends a placeholder message that animates through frames
                           while waiting, then is edited with the real response
                           rendered in MarkdownV2.
                           Use for AI chat where latency can be several seconds.
"""
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from telegram import Message, Bot
from telegram.constants import ChatAction, ParseMode
from telegram.error import TelegramError

from app.handlers.markdown import md_to_tgv2

logger = logging.getLogger(__name__)

# Animation frames cycled every FRAME_INTERVAL seconds while waiting
_THINKING_FRAMES = [
    "🤔 Thinking",
    "🤔 Thinking.",
    "🤔 Thinking..",
    "🤔 Thinking...",
    "💭 Processing",
    "💭 Processing.",
    "💭 Processing..",
    "💭 Processing...",
    "⚡ Almost there",
    "⚡ Almost there.",
    "⚡ Almost there..",
    "⚡ Almost there...",
]

_FRAME_INTERVAL = 1.2  # seconds between frame updates


# ──────────────────────────────────────────────
# Simple typing indicator
# ──────────────────────────────────────────────

@asynccontextmanager
async def typing_action(bot: Bot, chat_id: int) -> AsyncIterator[None]:
    """
    Context manager that keeps the "typing…" indicator alive for the
    duration of the block, refreshing every 4 seconds.

    Usage::

        async with typing_action(bot, chat_id):
            result = await some_api_call()
    """
    stop_event = asyncio.Event()

    async def _keep_typing() -> None:
        while not stop_event.is_set():
            try:
                await bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
            except TelegramError:
                pass
            try:
                await asyncio.wait_for(
                    asyncio.shield(asyncio.ensure_future(stop_event.wait())),
                    timeout=4.0,
                )
            except asyncio.TimeoutError:
                pass

    task = asyncio.create_task(_keep_typing())
    try:
        yield
    finally:
        stop_event.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


# ──────────────────────────────────────────────
# Animated thinking message (for AI chat)
# ──────────────────────────────────────────────

class ThinkingMessage:
    """
    Sends a placeholder "thinking" message and animates it through frames
    while an AI response is being generated. Call finish() to replace the
    placeholder with the real response, or error() to show an error.

    Usage::

        thinking = await ThinkingMessage.send(update.message)
        try:
            result = await lux.send_message(...)
            await thinking.finish(result["assistant_message"]["content"])
        except LuxApiError as exc:
            await thinking.error(exc.message)
    """

    def __init__(self, message: Message) -> None:
        self._message = message
        self._stop = asyncio.Event()
        self._task: asyncio.Task | None = None

    @classmethod
    async def send(cls, parent_message: Message) -> "ThinkingMessage":
        """Send the initial placeholder and start animating."""
        msg = await parent_message.reply_text(
            _THINKING_FRAMES[0],
            parse_mode=ParseMode.HTML,
        )
        instance = cls(msg)
        instance._task = asyncio.create_task(instance._animate())
        return instance

    async def _animate(self) -> None:
        frame_idx = 0
        while not self._stop.is_set():
            await asyncio.sleep(_FRAME_INTERVAL)
            if self._stop.is_set():
                break
            frame_idx = (frame_idx + 1) % len(_THINKING_FRAMES)
            try:
                await self._message.edit_text(
                    _THINKING_FRAMES[frame_idx],
                    parse_mode=ParseMode.HTML,
                )
            except TelegramError:
                # Message may have been deleted or is too old — stop animating
                break

    async def _stop_animation(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def finish(self, text: str, **kwargs) -> None:
        """Replace the placeholder with the final response rendered in MarkdownV2."""
        await self._stop_animation()
        try:
            tg_text = md_to_tgv2(text)
            await self._message.edit_text(
                tg_text,
                parse_mode=ParseMode.MARKDOWN_V2,
                **kwargs,
            )
        except TelegramError as exc:
            logger.warning("MarkdownV2 render failed (%s), falling back to plain text", exc)
            # Fallback: send as plain text so the user always gets a response
            try:
                await self._message.edit_text(text)
            except TelegramError as exc2:
                logger.warning("Could not edit thinking message: %s", exc2)

    async def error(self, message: str) -> None:
        """Replace the placeholder with an error message."""
        from html import escape
        await self._stop_animation()
        try:
            await self._message.edit_text(
                f"❌ {escape(str(message))}",
                parse_mode=ParseMode.HTML,
            )
        except TelegramError as exc:
            logger.warning("Could not edit thinking message with error: %s", exc)
