"""Tests for LuxClient — the HTTP client wrapper around the Lux API."""
import json
import pytest
import httpx
from unittest.mock import AsyncMock, patch, MagicMock

from app.services.lux_client import LuxClient, LuxApiError, _unwrap


# ─── Helper: build a fake httpx.Response ─────────────────────────────────────

def _resp(data=None, is_error=False, error_msg="Error", status_code=200) -> httpx.Response:
    if is_error:
        body = {"data": None, "is_error": True, "error": {"message": error_msg, "details": None}}
    else:
        body = {"data": data, "is_error": False, "error": None}
    return httpx.Response(status_code=status_code, json=body)


# ─── _unwrap ─────────────────────────────────────────────────────────────────

class TestUnwrap:
    def test_returns_data_on_success(self):
        resp = _resp(data={"key": "value"})
        assert _unwrap(resp) == {"key": "value"}

    def test_raises_lux_api_error_on_is_error(self):
        resp = _resp(is_error=True, error_msg="Not found")
        with pytest.raises(LuxApiError) as exc_info:
            _unwrap(resp)
        assert exc_info.value.message == "Not found"

    def test_raises_lux_api_error_with_default_message(self):
        body = {"data": None, "is_error": True, "error": {}}
        resp = httpx.Response(200, json=body)
        with pytest.raises(LuxApiError) as exc_info:
            _unwrap(resp)
        assert "Unknown API error" in exc_info.value.message

    def test_returns_none_when_no_data_key(self):
        resp = httpx.Response(200, json={"is_error": False})
        assert _unwrap(resp) is None

    def test_raises_on_non_json_non_ok_response(self):
        resp = httpx.Response(500, text="Internal Server Error")
        with pytest.raises(Exception):
            _unwrap(resp)


# ─── LuxClient unauthenticated methods ───────────────────────────────────────

@pytest.fixture
def client():
    return LuxClient(base_url="http://testserver")


class TestLuxClientAuth:
    @pytest.mark.asyncio
    async def test_register_posts_correct_payload(self, client):
        expected = {"message": "Verification code sent.", "user": None}
        mock_resp = _resp(data=expected)

        with patch.object(client, "_client") as mock_ctx:
            mock_http = AsyncMock()
            mock_http.post = AsyncMock(return_value=mock_resp)
            mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_http)
            mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await client.register("Alice", "alice@example.com", "password123")
            assert result == expected
            mock_http.post.assert_awaited_once_with(
                "/auth/register",
                json={"name": "Alice", "email": "alice@example.com", "password": "password123"},
            )

    @pytest.mark.asyncio
    async def test_register_raises_on_api_error(self, client):
        mock_resp = _resp(is_error=True, error_msg="Email already registered")

        with patch.object(client, "_client") as mock_ctx:
            mock_http = AsyncMock()
            mock_http.post = AsyncMock(return_value=mock_resp)
            mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_http)
            mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            with pytest.raises(LuxApiError) as exc_info:
                await client.register("Alice", "alice@example.com", "password123")
            assert exc_info.value.message == "Email already registered"

    @pytest.mark.asyncio
    async def test_login_returns_token_data(self, client, token_response):
        mock_resp = _resp(data=token_response)

        with patch.object(client, "_client") as mock_ctx:
            mock_http = AsyncMock()
            mock_http.post = AsyncMock(return_value=mock_resp)
            mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_http)
            mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await client.login("alice@example.com", "password123")
            assert result["access_token"] == "access-abc"
            assert result["refresh_token"] == "refresh-xyz"

    @pytest.mark.asyncio
    async def test_login_raises_on_wrong_credentials(self, client):
        mock_resp = _resp(is_error=True, error_msg="Incorrect email or password")

        with patch.object(client, "_client") as mock_ctx:
            mock_http = AsyncMock()
            mock_http.post = AsyncMock(return_value=mock_resp)
            mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_http)
            mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            with pytest.raises(LuxApiError) as exc_info:
                await client.login("alice@example.com", "wrongpass")
            assert "Incorrect" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_verify_email_posts_correct_payload(self, client, token_response):
        mock_resp = _resp(data=token_response)

        with patch.object(client, "_client") as mock_ctx:
            mock_http = AsyncMock()
            mock_http.post = AsyncMock(return_value=mock_resp)
            mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_http)
            mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await client.verify_email("alice@example.com", "123456")
            mock_http.post.assert_awaited_once_with(
                "/auth/verify-email",
                json={"email": "alice@example.com", "code": "123456"},
            )
            assert result["access_token"] == "access-abc"

    @pytest.mark.asyncio
    async def test_forgot_password_posts_email(self, client):
        mock_resp = _resp(data={"message": "Reset code sent."})

        with patch.object(client, "_client") as mock_ctx:
            mock_http = AsyncMock()
            mock_http.post = AsyncMock(return_value=mock_resp)
            mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_http)
            mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            await client.forgot_password("alice@example.com")
            mock_http.post.assert_awaited_once_with(
                "/auth/forgot-password",
                json={"email": "alice@example.com"},
            )

    @pytest.mark.asyncio
    async def test_reset_password_posts_correct_payload(self, client):
        mock_resp = _resp(data={"message": "Password reset successfully."})

        with patch.object(client, "_client") as mock_ctx:
            mock_http = AsyncMock()
            mock_http.post = AsyncMock(return_value=mock_resp)
            mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_http)
            mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            await client.reset_password("alice@example.com", "654321", "newpass123")
            mock_http.post.assert_awaited_once_with(
                "/auth/reset-password",
                json={"email": "alice@example.com", "code": "654321", "new_password": "newpass123"},
            )

    @pytest.mark.asyncio
    async def test_get_me_attaches_bearer_token(self, client):
        user_data = {"id": "u1", "name": "Alice", "email": "alice@example.com"}
        mock_resp = _resp(data=user_data)

        with patch.object(client, "_client") as mock_ctx:
            mock_http = AsyncMock()
            mock_http.get = AsyncMock(return_value=mock_resp)
            mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_http)
            mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await client.get_me("access-abc")
            mock_http.get.assert_awaited_once_with(
                "/auth/me",
                headers={"Authorization": "Bearer access-abc"},
            )
            assert result["name"] == "Alice"


# ─── LuxClient authenticated methods (token refresh) ─────────────────────────

class TestLuxClientAuthedRequests:
    @pytest.mark.asyncio
    async def test_authed_request_raises_when_no_tokens(self, client):
        with patch("app.services.lux_client.token_store") as mock_store:
            mock_store.get_tokens = AsyncMock(return_value=None)

            with pytest.raises(LuxApiError) as exc_info:
                await client._authed_request(111, "GET", "/chats")
            assert "Not authenticated" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_authed_request_attaches_bearer_token(self, client):
        mock_resp = _resp(data=[])

        with patch("app.services.lux_client.token_store") as mock_store:
            mock_store.get_tokens = AsyncMock(return_value={
                "access_token": "access-abc",
                "refresh_token": "refresh-xyz",
            })

            with patch.object(client, "_client") as mock_ctx:
                mock_http = AsyncMock()
                mock_http.request = AsyncMock(return_value=mock_resp)
                mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_http)
                mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

                await client._authed_request(111, "GET", "/chats")
                call_kwargs = mock_http.request.call_args
                assert call_kwargs[1]["headers"]["Authorization"] == "Bearer access-abc"

    @pytest.mark.asyncio
    async def test_authed_request_refreshes_on_401(self, client, token_response):
        """On a 401, the client should refresh the token and retry."""
        body_401 = {"data": None, "is_error": True, "error": {"message": "Unauthorized"}}
        resp_401 = httpx.Response(401, json=body_401)
        resp_ok = _resp(data=[])

        new_tokens = {"access_token": "new-access", "refresh_token": "new-refresh"}

        with patch("app.services.lux_client.token_store") as mock_store:
            mock_store.get_tokens = AsyncMock(return_value={
                "access_token": "old-access",
                "refresh_token": "old-refresh",
            })
            mock_store.save_tokens = AsyncMock()

            with patch.object(client, "_client") as mock_ctx, \
                 patch.object(client, "_refresh", new_callable=AsyncMock) as mock_refresh:

                mock_refresh.return_value = new_tokens
                mock_http = AsyncMock()
                mock_http.request = AsyncMock(side_effect=[resp_401, resp_ok])
                mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_http)
                mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

                await client._authed_request(111, "GET", "/chats")
                mock_refresh.assert_awaited_once()
                mock_store.save_tokens.assert_awaited_once_with(
                    111, "new-access", "new-refresh"
                )
                assert mock_http.request.await_count == 2

    @pytest.mark.asyncio
    async def test_authed_request_raises_session_expired_if_refresh_fails(self, client):
        body_401 = {"data": None, "is_error": True, "error": {"message": "Unauthorized"}}
        resp_401 = httpx.Response(401, json=body_401)

        with patch("app.services.lux_client.token_store") as mock_store:
            mock_store.get_tokens = AsyncMock(return_value={
                "access_token": "old-access",
                "refresh_token": "old-refresh",
            })

            with patch.object(client, "_client") as mock_ctx, \
                 patch.object(client, "_refresh", new_callable=AsyncMock) as mock_refresh:

                mock_refresh.side_effect = LuxApiError("Refresh failed")
                mock_http = AsyncMock()
                mock_http.request = AsyncMock(return_value=resp_401)
                mock_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_http)
                mock_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

                with pytest.raises(LuxApiError) as exc_info:
                    await client._authed_request(111, "GET", "/chats")
                assert "session has expired" in exc_info.value.message.lower()

    @pytest.mark.asyncio
    async def test_create_chat_calls_post_chats(self, client, chat_session):
        with patch("app.services.lux_client.token_store") as mock_store, \
             patch.object(client, "_authed_request", new_callable=AsyncMock) as mock_req:
            mock_req.return_value = chat_session
            result = await client.create_chat(111)
            mock_req.assert_awaited_once_with(111, "POST", "/chats", json={})
            assert result["id"] == "session-1"

    @pytest.mark.asyncio
    async def test_list_chats_returns_list(self, client, chat_list):
        with patch.object(client, "_authed_request", new_callable=AsyncMock) as mock_req:
            mock_req.return_value = chat_list
            result = await client.list_chats(111)
            assert isinstance(result, list)
            assert len(result) == 2

    @pytest.mark.asyncio
    async def test_list_chats_returns_empty_list_on_non_list_data(self, client):
        with patch.object(client, "_authed_request", new_callable=AsyncMock) as mock_req:
            mock_req.return_value = None
            result = await client.list_chats(111)
            assert result == []

    @pytest.mark.asyncio
    async def test_delete_chat_calls_delete_endpoint(self, client):
        with patch.object(client, "_authed_request", new_callable=AsyncMock) as mock_req:
            mock_req.return_value = None
            await client.delete_chat(111, "session-1")
            mock_req.assert_awaited_once_with(111, "DELETE", "/chats/session-1")

    @pytest.mark.asyncio
    async def test_send_message_calls_correct_endpoint(self, client, message_exchange):
        with patch.object(client, "_authed_request", new_callable=AsyncMock) as mock_req:
            mock_req.return_value = message_exchange
            result = await client.send_message(111, "session-1", "Hello AI")
            mock_req.assert_awaited_once_with(
                111,
                "POST",
                "/chats/session-1/messages",
                json={"content": "Hello AI"},
                headers={},
            )
            assert result["assistant_message"]["content"] == "Hi there!"

    @pytest.mark.asyncio
    async def test_send_message_includes_llm_model_header(self, client, message_exchange):
        with patch.object(client, "_authed_request", new_callable=AsyncMock) as mock_req:
            mock_req.return_value = message_exchange
            await client.send_message(111, "session-1", "Hello", llm_model="openai/gpt-4o")
            call_kwargs = mock_req.call_args[1]
            assert call_kwargs["headers"]["X-LLM-Model"] == "openai/gpt-4o"
