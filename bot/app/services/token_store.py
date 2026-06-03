"""Redis-backed per-user token and state storage."""
import json
import logging
from typing import Optional

import redis.asyncio as redis

from app.settings import settings

logger = logging.getLogger(__name__)

_redis_client: Optional[redis.Redis] = None

# Key TTLs
_TOKEN_TTL = 60 * 60 * 24 * 7   # 7 days
_STATE_TTL = 300                  # 5 minutes (default)
_SESSION_TTL = 60 * 60 * 24 * 7  # 7 days


def _get_client() -> redis.Redis:
    """Lazily initialise and return the Redis client."""
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis_client


# ──────────────────────────────────────────────
# Token helpers
# ──────────────────────────────────────────────

async def save_tokens(user_id: int, access: str, refresh: str) -> None:
    """Persist access & refresh tokens for a Telegram user."""
    key = f"lux:tokens:{user_id}"
    value = json.dumps({"access_token": access, "refresh_token": refresh})
    await _get_client().set(key, value, ex=_TOKEN_TTL)


async def get_tokens(user_id: int) -> Optional[dict]:
    """Return ``{"access_token": ..., "refresh_token": ...}`` or ``None``."""
    key = f"lux:tokens:{user_id}"
    raw = await _get_client().get(key)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, Exception):
        logger.warning("Failed to decode tokens for user %s", user_id)
        return None


async def clear_tokens(user_id: int) -> None:
    """Delete stored tokens for a Telegram user."""
    key = f"lux:tokens:{user_id}"
    await _get_client().delete(key)


# ──────────────────────────────────────────────
# State helpers (multi-step flows)
# ──────────────────────────────────────────────

async def save_state(user_id: int, state: dict, ttl: int = _STATE_TTL) -> None:
    """Save arbitrary state dict for a Telegram user (default TTL 5 min)."""
    key = f"lux:state:{user_id}"
    await _get_client().set(key, json.dumps(state), ex=ttl)


async def get_state(user_id: int) -> Optional[dict]:
    """Return the stored state dict or ``None``."""
    key = f"lux:state:{user_id}"
    raw = await _get_client().get(key)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, Exception):
        logger.warning("Failed to decode state for user %s", user_id)
        return None


async def clear_state(user_id: int) -> None:
    """Delete the state entry for a Telegram user."""
    key = f"lux:state:{user_id}"
    await _get_client().delete(key)


# ──────────────────────────────────────────────
# Active chat session helpers
# ──────────────────────────────────────────────

async def save_active_session(user_id: int, session_id: str) -> None:
    """Remember which Lux chat session is currently active for a user."""
    key = f"lux:session:{user_id}"
    await _get_client().set(key, session_id, ex=_SESSION_TTL)


async def get_active_session(user_id: int) -> Optional[str]:
    """Return the active Lux chat session ID or ``None``."""
    key = f"lux:session:{user_id}"
    return await _get_client().get(key)


async def clear_active_session(user_id: int) -> None:
    """Delete the active session record for a Telegram user."""
    key = f"lux:session:{user_id}"
    await _get_client().delete(key)

# ──────────────────────────────────────────────
# LLM model preference
# ──────────────────────────────────────────────

_MODEL_TTL = 60 * 60 * 24 * 30  # 30 days
_DEFAULT_MODEL = "gemini/gemini-2.5-flash"


async def save_llm_model(user_id: int, model_id: str) -> None:
    """Persist the user's preferred LLM model."""
    key = f"lux:model:{user_id}"
    await _get_client().set(key, model_id, ex=_MODEL_TTL)


async def get_llm_model(user_id: int) -> str:
    """Return the user's preferred LLM model, falling back to the default."""
    key = f"lux:model:{user_id}"
    value = await _get_client().get(key)
    return value or _DEFAULT_MODEL
