"""Tests for the FastAPI app endpoints in main.py."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    with patch("telegram.Bot.__init__", return_value=None):
        from main import app
        return TestClient(app)


class TestHealthEndpoint:
    def test_health_returns_ok(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


class TestWebhookEndpoint:
    def test_webhook_returns_ok_on_unknown_update(self, client):
        """Any well-formed payload should return {"ok": True}."""
        with patch("main.handle_message", new_callable=AsyncMock) as mock_msg, \
             patch("main.handle_callback_query", new_callable=AsyncMock), \
             patch("telegram.Update.de_json") as mock_de_json:

            fake_update = MagicMock()
            fake_update.message = None
            fake_update.callback_query = None
            mock_de_json.return_value = fake_update

            response = client.post("/webhook", json={"update_id": 1})
            assert response.status_code == 200
            assert response.json() == {"ok": True}
            mock_msg.assert_not_called()

    def test_webhook_routes_message_update(self, client):
        with patch("main.handle_message", new_callable=AsyncMock) as mock_msg, \
             patch("main.handle_callback_query", new_callable=AsyncMock) as mock_cb, \
             patch("telegram.Update.de_json") as mock_de_json:

            fake_update = MagicMock()
            fake_update.message = MagicMock()
            fake_update.callback_query = None
            mock_de_json.return_value = fake_update

            response = client.post("/webhook", json={"update_id": 2})
            assert response.status_code == 200
            mock_msg.assert_awaited_once()
            mock_cb.assert_not_called()

    def test_webhook_routes_callback_query_update(self, client):
        with patch("main.handle_message", new_callable=AsyncMock) as mock_msg, \
             patch("main.handle_callback_query", new_callable=AsyncMock) as mock_cb, \
             patch("telegram.Update.de_json") as mock_de_json:

            fake_update = MagicMock()
            fake_update.message = None
            fake_update.callback_query = MagicMock()
            mock_de_json.return_value = fake_update

            response = client.post("/webhook", json={"update_id": 3})
            assert response.status_code == 200
            mock_msg.assert_not_called()
            mock_cb.assert_awaited_once()


class TestSetWebhookEndpoint:
    def test_set_webhook_missing_url_raises_400(self, client):
        with patch("main.settings") as mock_settings:
            mock_settings.webhook_url = None
            mock_settings.webhook_path = "/webhook"
            response = client.get("/set_webhook")
            assert response.status_code == 400

    def test_set_webhook_success(self, client):
        with patch("main.bot") as mock_bot, \
             patch("main.settings") as mock_settings:
            mock_settings.webhook_url = "https://example.com"
            mock_settings.webhook_path = "/webhook"
            mock_bot.set_webhook = AsyncMock(return_value=True)
            response = client.get("/set_webhook")
            assert response.status_code == 200
            assert "webhook" in response.json()

    def test_set_webhook_appends_path_when_missing(self, client):
        with patch("main.bot") as mock_bot, \
             patch("main.settings") as mock_settings:
            mock_settings.webhook_url = "https://example.com"
            mock_settings.webhook_path = "/webhook"
            mock_bot.set_webhook = AsyncMock(return_value=True)
            response = client.get("/set_webhook")
            assert response.json()["webhook"] == "https://example.com/webhook"

    def test_set_webhook_does_not_duplicate_path(self, client):
        with patch("main.bot") as mock_bot, \
             patch("main.settings") as mock_settings:
            mock_settings.webhook_url = "https://example.com/webhook"
            mock_settings.webhook_path = "/webhook"
            mock_bot.set_webhook = AsyncMock(return_value=True)
            response = client.get("/set_webhook")
            assert response.json()["webhook"] == "https://example.com/webhook"


class TestSetCommandsEndpoint:
    def test_set_commands_success(self, client):
        with patch("main.bot") as mock_bot:
            mock_bot.set_my_commands = AsyncMock(return_value=True)
            response = client.get("/set_commands")
            assert response.status_code == 200
            assert response.json() == {"status": "commands registered"}

    def test_set_commands_failure_returns_500(self, client):
        with patch("main.bot") as mock_bot:
            mock_bot.set_my_commands = AsyncMock(return_value=False)
            response = client.get("/set_commands")
            assert response.status_code == 500
