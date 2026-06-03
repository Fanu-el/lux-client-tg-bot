"""
Handlers package.

Injects the shared LuxClient instance and Bot instance into each feature module
and re-exports the two public entry points used by main.py.
"""
from telegram import Bot

from app.services.lux_client import LuxClient
from app.settings import settings
from app.handlers import auth, chat, profile, llm

# Single shared client — injected into every feature module
_lux = LuxClient(base_url=settings.lux_api_base_url)


def init(bot: Bot) -> None:
    """Call once at startup with the Bot instance to finish injection."""
    auth.lux = _lux
    auth._bot = bot
    chat.lux = _lux
    chat._bot = bot
    profile.lux = _lux
    profile._bot = bot


from app.handlers.router import handle_message, handle_callback_query  # noqa: E402

__all__ = ["handle_message", "handle_callback_query", "init"]
