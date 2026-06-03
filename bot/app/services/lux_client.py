"""Async HTTP client for the Lux FastAPI backend."""
import logging
from typing import Any, Optional

import httpx

from app.services import token_store

logger = logging.getLogger(__name__)


class LuxApiError(Exception):
    """Raised when the Lux API returns an error envelope."""

    def __init__(self, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


def _unwrap(response: httpx.Response) -> Any:
    """
    Unwrap the standard ``{data, error, is_error}`` envelope.

    Raises :class:`LuxApiError` when ``is_error`` is ``True``.
    Returns the ``data`` field on success.
    """
    try:
        body = response.json()
    except Exception:
        response.raise_for_status()
        return None

    if body.get("is_error"):
        error = body.get("error") or {}
        raise LuxApiError(
            message=error.get("message", "Unknown API error"),
            details=error.get("details"),
        )

    return body.get("data")


class LuxClient:
    """Thin async wrapper around the Lux REST API."""

    def __init__(self, base_url: str) -> None:
        self._base_url = base_url.rstrip("/")

    # ──────────────────────────────────────────────
    # Internal helpers
    # ──────────────────────────────────────────────

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self._base_url, timeout=30.0)

    async def _authed_request(
        self,
        user_id: int,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> Any:
        """
        Make an authenticated request.

        On HTTP 401 the token is refreshed once and the request is retried.
        """
        tokens = await token_store.get_tokens(user_id)
        if tokens is None:
            raise LuxApiError("Not authenticated. Please /login first.")

        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {tokens['access_token']}"

        async with self._client() as client:
            response = await client.request(method, path, headers=headers, **kwargs)

            if response.status_code == 401:
                # Attempt a token refresh and retry once
                try:
                    new_tokens = await self._refresh(tokens["refresh_token"], client)
                    await token_store.save_tokens(
                        user_id,
                        new_tokens["access_token"],
                        new_tokens["refresh_token"],
                    )
                    headers["Authorization"] = f"Bearer {new_tokens['access_token']}"
                    response = await client.request(method, path, headers=headers, **kwargs)
                except (LuxApiError, Exception) as exc:
                    raise LuxApiError(
                        "Your session has expired. Please /login again."
                    ) from exc

        return _unwrap(response)

    async def _refresh(
        self,
        refresh_token: str,
        client: Optional[httpx.AsyncClient] = None,
    ) -> dict:
        """Call ``POST /auth/refresh`` and return the new token payload."""
        payload = {"refresh_token": refresh_token}
        if client:
            response = await client.post("/auth/refresh", json=payload)
        else:
            async with self._client() as c:
                response = await c.post("/auth/refresh", json=payload)
        return _unwrap(response)

    # ──────────────────────────────────────────────
    # Auth endpoints (unauthenticated)
    # ──────────────────────────────────────────────

    async def register(self, name: str, email: str, password: str) -> dict:
        async with self._client() as client:
            response = await client.post(
                "/auth/register",
                json={"name": name, "email": email, "password": password},
            )
        return _unwrap(response)

    async def login(self, email: str, password: str) -> dict:
        """Returns the full token response including user info."""
        async with self._client() as client:
            response = await client.post(
                "/auth/login",
                json={"email": email, "password": password},
            )
        return _unwrap(response)

    async def verify_email(self, email: str, code: str) -> dict:
        async with self._client() as client:
            response = await client.post(
                "/auth/verify-email",
                json={"email": email, "code": code},
            )
        return _unwrap(response)

    async def resend_verification_code(self, email: str) -> dict:
        async with self._client() as client:
            response = await client.post(
                "/auth/resend-verification-code",
                json={"email": email},
            )
        return _unwrap(response)

    async def forgot_password(self, email: str) -> dict:
        async with self._client() as client:
            response = await client.post(
                "/auth/forgot-password",
                json={"email": email},
            )
        return _unwrap(response)

    async def reset_password(self, email: str, code: str, new_password: str) -> dict:
        async with self._client() as client:
            response = await client.post(
                "/auth/reset-password",
                json={"email": email, "code": code, "new_password": new_password},
            )
        return _unwrap(response)

    async def get_me(self, access_token: str) -> dict:
        """Fetch the current user profile using a known access token."""
        async with self._client() as client:
            response = await client.get(
                "/auth/me",
                headers={"Authorization": f"Bearer {access_token}"},
            )
        return _unwrap(response)

    async def refresh_tokens(self, refresh_token: str) -> dict:
        return await self._refresh(refresh_token)

    # ──────────────────────────────────────────────
    # Chat endpoints (authenticated)
    # ──────────────────────────────────────────────

    async def create_chat(self, user_id: int) -> dict:
        return await self._authed_request(user_id, "POST", "/chats", json={})

    async def list_chats(self, user_id: int) -> list:
        data = await self._authed_request(user_id, "GET", "/chats")
        return data if isinstance(data, list) else []

    async def get_chat(self, user_id: int, session_id: str) -> dict:
        return await self._authed_request(user_id, "GET", f"/chats/{session_id}")

    async def delete_chat(self, user_id: int, session_id: str) -> None:
        await self._authed_request(user_id, "DELETE", f"/chats/{session_id}")

    async def rename_chat(self, user_id: int, session_id: str, title: str) -> dict:
        return await self._authed_request(
            user_id, "PATCH", f"/chats/{session_id}", json={"title": title}
        )

    async def update_profile(self, user_id: int, name: str) -> dict:
        return await self._authed_request(
            user_id, "PATCH", "/users/update-profile", json={"name": name}
        )

    async def send_message(
        self,
        user_id: int,
        session_id: str,
        content: str,
        llm_model: Optional[str] = None,
    ) -> dict:
        """Send a user message and return ``{user_message, assistant_message}``."""
        extra_headers: dict[str, str] = {}
        if llm_model:
            extra_headers["X-LLM-Model"] = llm_model

        return await self._authed_request(
            user_id,
            "POST",
            f"/chats/{session_id}/messages",
            json={"content": content},
            headers=extra_headers,
        )
