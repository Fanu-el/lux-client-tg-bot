"""Pytest configuration and shared fixtures."""
import os
import sys
import pytest
from unittest.mock import AsyncMock, MagicMock

# Ensure project root is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Set required env vars before any app imports
os.environ.setdefault("TELEGRAM_TOKEN", "test_token_123:ABC")
os.environ.setdefault("LUX_API_BASE_URL", "http://localhost:7783")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("WEBHOOK_URL", "https://example.com")
os.environ.setdefault("WEBHOOK_PATH", "/webhook")


# ─── Telegram Update factories ────────────────────────────────────────────────

def _make_user(user_id: int = 111, first_name: str = "Alice") -> MagicMock:
    user = MagicMock()
    user.id = user_id
    user.first_name = first_name
    user.is_bot = False
    return user


def _make_message(text: str, user_id: int = 111, first_name: str = "Alice") -> MagicMock:
    chat = MagicMock()
    chat.send_action = AsyncMock()

    message = MagicMock()
    message.text = text
    message.chat = chat
    message.from_user = _make_user(user_id, first_name)
    message.reply_text = AsyncMock()
    return message


def _make_update(text: str = "hello", user_id: int = 111, first_name: str = "Alice") -> MagicMock:
    update = MagicMock()
    update.message = _make_message(text, user_id, first_name)
    update.effective_user = _make_user(user_id, first_name)
    update.callback_query = None
    return update


def _make_callback_update(data: str, user_id: int = 111) -> MagicMock:
    query = MagicMock()
    query.data = data
    query.from_user = _make_user(user_id)
    query.answer = AsyncMock()
    query.edit_message_text = AsyncMock()

    update = MagicMock()
    update.callback_query = query
    update.message = None
    update.effective_user = _make_user(user_id)
    return update


# ─── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def user_id() -> int:
    return 111


@pytest.fixture
def make_update():
    """Factory fixture — call it with custom text / user_id."""
    return _make_update


@pytest.fixture
def make_callback_update():
    """Factory fixture for callback query updates."""
    return _make_callback_update


@pytest.fixture
def update(make_update):
    return make_update()


@pytest.fixture
def token_response() -> dict:
    return {
        "access_token": "access-abc",
        "refresh_token": "refresh-xyz",
        "token_type": "bearer",
        "user": {"id": "u1", "name": "Alice", "email": "alice@example.com", "role": "user"},
    }


@pytest.fixture
def chat_session() -> dict:
    return {"id": "session-1", "title": "My Chat", "status": "active"}


@pytest.fixture
def chat_list() -> list:
    return [
        {"id": "session-1", "title": "Chat One", "status": "active"},
        {"id": "session-2", "title": "Chat Two", "status": "active"},
    ]


@pytest.fixture
def message_exchange() -> dict:
    return {
        "user_message": {"id": "m1", "role": "user", "content": "Hello"},
        "assistant_message": {"id": "m2", "role": "assistant", "content": "Hi there!"},
    }
