"""Tests for token_store — Redis-backed per-user storage."""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# Patch the Redis client at module level so no real connection is made
@pytest.fixture(autouse=True)
def mock_redis():
    """Replace the lazy Redis client with an in-memory async mock."""
    fake = AsyncMock()
    # Simulate a simple in-memory store for get/set/delete
    store: dict = {}

    async def _set(key, value, ex=None):
        store[key] = value

    async def _get(key):
        return store.get(key)

    async def _delete(key):
        store.pop(key, None)

    fake.set = AsyncMock(side_effect=_set)
    fake.get = AsyncMock(side_effect=_get)
    fake.delete = AsyncMock(side_effect=_delete)

    with patch("app.services.token_store._redis_client", fake), \
         patch("app.services.token_store._get_client", return_value=fake):
        yield fake, store


# ─── Tokens ──────────────────────────────────────────────────────────────────

class TestTokenHelpers:
    @pytest.mark.asyncio
    async def test_save_and_get_tokens(self):
        from app.services import token_store
        await token_store.save_tokens(111, "access-abc", "refresh-xyz")
        result = await token_store.get_tokens(111)
        assert result == {"access_token": "access-abc", "refresh_token": "refresh-xyz"}

    @pytest.mark.asyncio
    async def test_get_tokens_returns_none_when_missing(self):
        from app.services import token_store
        result = await token_store.get_tokens(999)
        assert result is None

    @pytest.mark.asyncio
    async def test_clear_tokens_removes_entry(self):
        from app.services import token_store
        await token_store.save_tokens(111, "access-abc", "refresh-xyz")
        await token_store.clear_tokens(111)
        result = await token_store.get_tokens(111)
        assert result is None

    @pytest.mark.asyncio
    async def test_tokens_stored_under_correct_key(self, mock_redis):
        from app.services import token_store
        fake, store = mock_redis
        await token_store.save_tokens(222, "acc", "ref")
        assert "lux:tokens:222" in store

    @pytest.mark.asyncio
    async def test_get_tokens_handles_corrupt_json(self, mock_redis):
        from app.services import token_store
        fake, store = mock_redis
        store["lux:tokens:111"] = "not-valid-json"
        result = await token_store.get_tokens(111)
        assert result is None


# ─── State ───────────────────────────────────────────────────────────────────

class TestStateHelpers:
    @pytest.mark.asyncio
    async def test_save_and_get_state(self):
        from app.services import token_store
        state = {"awaiting": "login_email", "email": "alice@example.com"}
        await token_store.save_state(111, state)
        result = await token_store.get_state(111)
        assert result == state

    @pytest.mark.asyncio
    async def test_get_state_returns_none_when_missing(self):
        from app.services import token_store
        result = await token_store.get_state(999)
        assert result is None

    @pytest.mark.asyncio
    async def test_clear_state_removes_entry(self):
        from app.services import token_store
        await token_store.save_state(111, {"awaiting": "login_email"})
        await token_store.clear_state(111)
        result = await token_store.get_state(111)
        assert result is None

    @pytest.mark.asyncio
    async def test_state_stored_under_correct_key(self, mock_redis):
        from app.services import token_store
        fake, store = mock_redis
        await token_store.save_state(333, {"awaiting": "register_name"})
        assert "lux:state:333" in store

    @pytest.mark.asyncio
    async def test_get_state_handles_corrupt_json(self, mock_redis):
        from app.services import token_store
        fake, store = mock_redis
        store["lux:state:111"] = "{broken"
        result = await token_store.get_state(111)
        assert result is None

    @pytest.mark.asyncio
    async def test_overwriting_state_replaces_previous(self):
        from app.services import token_store
        await token_store.save_state(111, {"awaiting": "register_name"})
        await token_store.save_state(111, {"awaiting": "register_email", "name": "Alice"})
        result = await token_store.get_state(111)
        assert result["awaiting"] == "register_email"
        assert result["name"] == "Alice"


# ─── Active Session ───────────────────────────────────────────────────────────

class TestActiveSessionHelpers:
    @pytest.mark.asyncio
    async def test_save_and_get_active_session(self):
        from app.services import token_store
        await token_store.save_active_session(111, "session-42")
        result = await token_store.get_active_session(111)
        assert result == "session-42"

    @pytest.mark.asyncio
    async def test_get_active_session_returns_none_when_missing(self):
        from app.services import token_store
        result = await token_store.get_active_session(999)
        assert result is None

    @pytest.mark.asyncio
    async def test_clear_active_session_removes_entry(self):
        from app.services import token_store
        await token_store.save_active_session(111, "session-42")
        await token_store.clear_active_session(111)
        result = await token_store.get_active_session(111)
        assert result is None

    @pytest.mark.asyncio
    async def test_session_stored_under_correct_key(self, mock_redis):
        from app.services import token_store
        fake, store = mock_redis
        await token_store.save_active_session(444, "sess-1")
        assert "lux:session:444" in store

    @pytest.mark.asyncio
    async def test_overwriting_session_replaces_previous(self):
        from app.services import token_store
        await token_store.save_active_session(111, "session-1")
        await token_store.save_active_session(111, "session-2")
        result = await token_store.get_active_session(111)
        assert result == "session-2"
