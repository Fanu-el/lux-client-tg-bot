"""Tests for all Telegram message/command/callback handlers."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

# Patch token_store and lux client before importing handlers
import app.services.token_store as _ts
import app.services.lux_client as _lc


# ─── Fixtures ────────────────────────────────────────────────────────────────


@pytest.fixture
def mock_lux():
    """Patch the module-level `lux` LuxClient instance inside handlers."""
    with patch("app.services.handlers.lux") as m:
        yield m


@pytest.fixture
def mock_store():
    """Patch the token_store module inside handlers."""
    with patch("app.services.handlers.token_store") as m:
        m.get_tokens = AsyncMock(return_value=None)
        m.save_tokens = AsyncMock()
        m.clear_tokens = AsyncMock()
        m.get_state = AsyncMock(return_value=None)
        m.save_state = AsyncMock()
        m.clear_state = AsyncMock()
        m.get_active_session = AsyncMock(return_value=None)
        m.save_active_session = AsyncMock()
        m.clear_active_session = AsyncMock()
        yield m


# ─── /start ──────────────────────────────────────────────────────────────────

class TestHandleStart:
    @pytest.mark.asyncio
    async def test_start_logged_out_shows_login_register_buttons(
        self, update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_start
        mock_store.get_tokens.return_value = None
        await handle_start(update)
        update.message.reply_text.assert_awaited_once()
        call_kwargs = update.message.reply_text.call_args[1]
        keyboard = call_kwargs["reply_markup"]
        flat = [btn for row in keyboard.inline_keyboard for btn in row]
        labels = [b.callback_data for b in flat]
        assert "action_login" in labels
        assert "action_register" in labels

    @pytest.mark.asyncio
    async def test_start_logged_in_shows_welcome_back(
        self, update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_start
        mock_store.get_tokens.return_value = {
            "access_token": "abc", "refresh_token": "xyz"
        }
        await handle_start(update)
        update.message.reply_text.assert_awaited_once()
        text = update.message.reply_text.call_args[0][0]
        assert "Welcome back" in text

    @pytest.mark.asyncio
    async def test_start_greets_user_by_first_name(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_start
        mock_store.get_tokens.return_value = None
        upd = make_update(text="/start", first_name="Bob")
        await handle_start(upd)
        text = upd.message.reply_text.call_args[0][0]
        assert "Bob" in text


# ─── /help ───────────────────────────────────────────────────────────────────

class TestHandleHelp:
    @pytest.mark.asyncio
    async def test_help_contains_all_commands(self, update, mock_store, mock_lux):
        from app.services.handlers import handle_help
        await handle_help(update)
        text = update.message.reply_text.call_args[0][0]
        for cmd in ["/register", "/login", "/logout", "/me", "/newchat", "/chats", "/deletechat"]:
            assert cmd in text


# ─── /login ──────────────────────────────────────────────────────────────────

class TestHandleLogin:
    @pytest.mark.asyncio
    async def test_login_saves_state_and_asks_for_email(
        self, update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_login
        await handle_login(update)
        mock_store.save_state.assert_awaited_once_with(
            update.effective_user.id, {"awaiting": "login_email"}
        )
        text = update.message.reply_text.call_args[0][0]
        assert "email" in text.lower()


# ─── /register ───────────────────────────────────────────────────────────────

class TestHandleRegister:
    @pytest.mark.asyncio
    async def test_register_saves_state_and_asks_for_name(
        self, update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_register
        await handle_register(update)
        mock_store.save_state.assert_awaited_once_with(
            update.effective_user.id, {"awaiting": "register_name"}
        )
        text = update.message.reply_text.call_args[0][0]
        assert "name" in text.lower()


# ─── /logout ─────────────────────────────────────────────────────────────────

class TestHandleLogout:
    @pytest.mark.asyncio
    async def test_logout_clears_all_storage(self, update, mock_store, mock_lux):
        from app.services.handlers import handle_logout
        await handle_logout(update)
        mock_store.clear_tokens.assert_awaited_once_with(update.effective_user.id)
        mock_store.clear_state.assert_awaited_once_with(update.effective_user.id)
        mock_store.clear_active_session.assert_awaited_once_with(update.effective_user.id)

    @pytest.mark.asyncio
    async def test_logout_sends_farewell_message(self, update, mock_store, mock_lux):
        from app.services.handlers import handle_logout
        await handle_logout(update)
        text = update.message.reply_text.call_args[0][0]
        assert "logged out" in text.lower()


# ─── /me ─────────────────────────────────────────────────────────────────────

class TestHandleMe:
    @pytest.mark.asyncio
    async def test_me_not_logged_in(self, update, mock_store, mock_lux):
        from app.services.handlers import handle_me
        mock_store.get_tokens.return_value = None
        await handle_me(update)
        text = update.message.reply_text.call_args[0][0]
        assert "not logged in" in text.lower()

    @pytest.mark.asyncio
    async def test_me_shows_user_info(self, update, mock_store, mock_lux):
        from app.services.handlers import handle_me
        mock_store.get_tokens.return_value = {
            "access_token": "abc", "refresh_token": "xyz"
        }
        mock_lux.get_me = AsyncMock(return_value={
            "name": "Alice", "email": "alice@example.com", "role": "user"
        })
        await handle_me(update)
        text = update.message.reply_text.call_args[0][0]
        assert "Alice" in text
        assert "alice@example.com" in text

    @pytest.mark.asyncio
    async def test_me_shows_error_on_api_failure(self, update, mock_store, mock_lux):
        from app.services.handlers import handle_me
        from app.services.lux_client import LuxApiError
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_lux.get_me = AsyncMock(side_effect=LuxApiError("Unauthorized"))
        await handle_me(update)
        text = update.message.reply_text.call_args[0][0]
        assert "Unauthorized" in text


# ─── /newchat ────────────────────────────────────────────────────────────────

class TestHandleNewChat:
    @pytest.mark.asyncio
    async def test_newchat_not_logged_in(self, update, mock_store, mock_lux):
        from app.services.handlers import handle_new_chat
        mock_store.get_tokens.return_value = None
        await handle_new_chat(update)
        text = update.message.reply_text.call_args[0][0]
        assert "not logged in" in text.lower()

    @pytest.mark.asyncio
    async def test_newchat_creates_session_and_saves_it(
        self, update, mock_store, mock_lux, chat_session
    ):
        from app.services.handlers import handle_new_chat
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_lux.create_chat = AsyncMock(return_value=chat_session)
        await handle_new_chat(update)
        mock_store.save_active_session.assert_awaited_once_with(
            update.effective_user.id, "session-1"
        )
        text = update.message.reply_text.call_args[0][0]
        assert "My Chat" in text


# ─── /chats ──────────────────────────────────────────────────────────────────

class TestHandleListChats:
    @pytest.mark.asyncio
    async def test_list_chats_not_logged_in(self, update, mock_store, mock_lux):
        from app.services.handlers import handle_list_chats
        mock_store.get_tokens.return_value = None
        await handle_list_chats(update)
        text = update.message.reply_text.call_args[0][0]
        assert "not logged in" in text.lower()

    @pytest.mark.asyncio
    async def test_list_chats_empty(self, update, mock_store, mock_lux):
        from app.services.handlers import handle_list_chats
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_lux.list_chats = AsyncMock(return_value=[])
        await handle_list_chats(update)
        text = update.message.reply_text.call_args[0][0]
        assert "no chat sessions" in text.lower()

    @pytest.mark.asyncio
    async def test_list_chats_shows_inline_buttons(
        self, update, mock_store, mock_lux, chat_list
    ):
        from app.services.handlers import handle_list_chats
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_lux.list_chats = AsyncMock(return_value=chat_list)
        mock_store.get_active_session.return_value = "session-1"
        await handle_list_chats(update)
        call_kwargs = update.message.reply_text.call_args[1]
        keyboard = call_kwargs["reply_markup"]
        datas = [btn.callback_data for row in keyboard.inline_keyboard for btn in row]
        assert "activate_chat:session-1" in datas
        assert "activate_chat:session-2" in datas

    @pytest.mark.asyncio
    async def test_list_chats_marks_active_with_checkmark(
        self, update, mock_store, mock_lux, chat_list
    ):
        from app.services.handlers import handle_list_chats
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_lux.list_chats = AsyncMock(return_value=chat_list)
        mock_store.get_active_session.return_value = "session-1"
        await handle_list_chats(update)
        keyboard = update.message.reply_text.call_args[1]["reply_markup"]
        labels = [btn.text for row in keyboard.inline_keyboard for btn in row]
        assert any("✅" in lbl for lbl in labels)


# ─── /deletechat ─────────────────────────────────────────────────────────────

class TestHandleDeleteChat:
    @pytest.mark.asyncio
    async def test_deletechat_not_logged_in(self, update, mock_store, mock_lux):
        from app.services.handlers import handle_delete_chat
        mock_store.get_tokens.return_value = None
        await handle_delete_chat(update)
        text = update.message.reply_text.call_args[0][0]
        assert "not logged in" in text.lower()

    @pytest.mark.asyncio
    async def test_deletechat_no_sessions(self, update, mock_store, mock_lux):
        from app.services.handlers import handle_delete_chat
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_lux.list_chats = AsyncMock(return_value=[])
        await handle_delete_chat(update)
        text = update.message.reply_text.call_args[0][0]
        assert "no chat sessions" in text.lower()

    @pytest.mark.asyncio
    async def test_deletechat_shows_trash_buttons(
        self, update, mock_store, mock_lux, chat_list
    ):
        from app.services.handlers import handle_delete_chat
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_lux.list_chats = AsyncMock(return_value=chat_list)
        await handle_delete_chat(update)
        keyboard = update.message.reply_text.call_args[1]["reply_markup"]
        datas = [btn.callback_data for row in keyboard.inline_keyboard for btn in row]
        assert "delete_chat:session-1" in datas
        assert "delete_chat:session-2" in datas


# ─── Register state-machine steps ────────────────────────────────────────────

class TestRegisterSteps:
    @pytest.mark.asyncio
    async def test_step_name_advances_state(self, make_update, mock_store, mock_lux):
        from app.services.handlers import _step_register_name
        upd = make_update(text="Alice")
        state = {"awaiting": "register_name"}
        await _step_register_name(upd, state)
        saved = mock_store.save_state.call_args[0][1]
        assert saved["awaiting"] == "register_email"
        assert saved["name"] == "Alice"

    @pytest.mark.asyncio
    async def test_step_name_empty_stays_in_same_step(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import _step_register_name
        upd = make_update(text="   ")
        upd.message.text = "   "
        state = {"awaiting": "register_name"}
        await _step_register_name(upd, state)
        mock_store.save_state.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_step_email_invalid_does_not_advance(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import _step_register_email
        upd = make_update(text="notanemail")
        state = {"awaiting": "register_email", "name": "Alice"}
        await _step_register_email(upd, state)
        mock_store.save_state.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_step_email_valid_advances_state(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import _step_register_email
        upd = make_update(text="alice@example.com")
        state = {"awaiting": "register_email", "name": "Alice"}
        await _step_register_email(upd, state)
        saved = mock_store.save_state.call_args[0][1]
        assert saved["awaiting"] == "register_password"
        assert saved["email"] == "alice@example.com"

    @pytest.mark.asyncio
    async def test_step_password_too_short_stays(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import _step_register_password
        upd = make_update(text="short")
        state = {"awaiting": "register_password", "name": "Alice", "email": "alice@example.com"}
        await _step_register_password(upd, state)
        mock_lux.register.assert_not_called()

    @pytest.mark.asyncio
    async def test_step_password_calls_api_and_advances(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import _step_register_password
        upd = make_update(text="securepassword")
        state = {"awaiting": "register_password", "name": "Alice", "email": "alice@example.com"}
        mock_lux.register = AsyncMock(return_value={"message": "Verification sent."})
        await _step_register_password(upd, state)
        mock_lux.register.assert_awaited_once_with("Alice", "alice@example.com", "securepassword")
        saved = mock_store.save_state.call_args[0][1]
        assert saved["awaiting"] == "verify_email_code"

    @pytest.mark.asyncio
    async def test_step_password_clears_state_on_api_error(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import _step_register_password
        from app.services.lux_client import LuxApiError
        upd = make_update(text="securepassword")
        state = {"awaiting": "register_password", "name": "Alice", "email": "alice@example.com"}
        mock_lux.register = AsyncMock(side_effect=LuxApiError("Email already registered"))
        await _step_register_password(upd, state)
        mock_store.clear_state.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_step_verify_email_saves_tokens_on_success(
        self, make_update, mock_store, mock_lux, token_response
    ):
        from app.services.handlers import _step_verify_email_code
        upd = make_update(text="123456")
        state = {"awaiting": "verify_email_code", "email": "alice@example.com"}
        mock_lux.verify_email = AsyncMock(return_value=token_response)
        await _step_verify_email_code(upd, state)
        mock_store.save_tokens.assert_awaited_once_with(
            upd.effective_user.id, "access-abc", "refresh-xyz"
        )
        mock_store.clear_state.assert_awaited_once()


# ─── Login state-machine steps ────────────────────────────────────────────────

class TestLoginSteps:
    @pytest.mark.asyncio
    async def test_step_login_email_invalid_stays(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import _step_login_email
        upd = make_update(text="notvalid")
        state = {"awaiting": "login_email"}
        await _step_login_email(upd, state)
        mock_store.save_state.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_step_login_email_valid_advances(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import _step_login_email
        upd = make_update(text="alice@example.com")
        state = {"awaiting": "login_email"}
        await _step_login_email(upd, state)
        saved = mock_store.save_state.call_args[0][1]
        assert saved["awaiting"] == "login_password"
        assert saved["email"] == "alice@example.com"

    @pytest.mark.asyncio
    async def test_step_login_password_saves_tokens_on_success(
        self, make_update, mock_store, mock_lux, token_response
    ):
        from app.services.handlers import _step_login_password
        upd = make_update(text="mypassword")
        state = {"awaiting": "login_password", "email": "alice@example.com"}
        mock_lux.login = AsyncMock(return_value=token_response)
        await _step_login_password(upd, state)
        mock_store.save_tokens.assert_awaited_once_with(
            upd.effective_user.id, "access-abc", "refresh-xyz"
        )
        mock_store.clear_state.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_step_login_password_clears_state_on_error(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import _step_login_password
        from app.services.lux_client import LuxApiError
        upd = make_update(text="wrongpass")
        state = {"awaiting": "login_password", "email": "alice@example.com"}
        mock_lux.login = AsyncMock(side_effect=LuxApiError("Incorrect email or password"))
        await _step_login_password(upd, state)
        mock_store.clear_state.assert_awaited_once()
        text = upd.message.reply_text.call_args[0][0]
        assert "Incorrect" in text


# ─── Chat message flow ────────────────────────────────────────────────────────

class TestChatMessageFlow:
    @pytest.mark.asyncio
    async def test_chat_prompts_login_when_not_logged_in(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import _handle_chat_message
        upd = make_update(text="Hello AI")
        mock_store.get_tokens.return_value = None
        await _handle_chat_message(upd)
        upd.message.reply_text.assert_awaited_once()
        text = upd.message.reply_text.call_args[0][0]
        assert "logged in" in text.lower()

    @pytest.mark.asyncio
    async def test_chat_auto_creates_session_when_none_active(
        self, make_update, mock_store, mock_lux, chat_session, message_exchange
    ):
        from app.services.handlers import _handle_chat_message
        upd = make_update(text="Hello AI")
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_store.get_active_session.return_value = None
        mock_lux.create_chat = AsyncMock(return_value=chat_session)
        mock_lux.send_message = AsyncMock(return_value=message_exchange)
        await _handle_chat_message(upd)
        mock_lux.create_chat.assert_awaited_once()
        mock_store.save_active_session.assert_awaited_once_with(
            upd.effective_user.id, "session-1"
        )

    @pytest.mark.asyncio
    async def test_chat_sends_message_and_replies(
        self, make_update, mock_store, mock_lux, message_exchange
    ):
        from app.services.handlers import _handle_chat_message
        upd = make_update(text="Hello AI")
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_store.get_active_session.return_value = "session-1"
        mock_lux.send_message = AsyncMock(return_value=message_exchange)
        await _handle_chat_message(upd)
        mock_lux.send_message.assert_awaited_once_with(
            upd.effective_user.id, "session-1", "Hello AI"
        )
        text = upd.message.reply_text.call_args[0][0]
        assert "Hi there" in text

    @pytest.mark.asyncio
    async def test_chat_clears_session_on_not_found_error(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import _handle_chat_message
        from app.services.lux_client import LuxApiError
        upd = make_update(text="Hello")
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_store.get_active_session.return_value = "session-old"
        mock_lux.send_message = AsyncMock(side_effect=LuxApiError("Session not found"))
        await _handle_chat_message(upd)
        mock_store.clear_active_session.assert_awaited_once()


# ─── handle_message router ────────────────────────────────────────────────────

class TestHandleMessageRouter:
    @pytest.mark.asyncio
    async def test_routes_start_command(self, make_update, mock_store, mock_lux):
        from app.services.handlers import handle_message
        upd = make_update(text="/start")
        mock_store.get_tokens.return_value = None
        await handle_message(upd)
        upd.message.reply_text.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_routes_unknown_command(self, make_update, mock_store, mock_lux):
        from app.services.handlers import handle_message
        upd = make_update(text="/unknown_command_xyz")
        mock_store.get_state.return_value = None
        await handle_message(upd)
        text = upd.message.reply_text.call_args[0][0]
        assert "Unknown command" in text

    @pytest.mark.asyncio
    async def test_routes_to_state_machine_when_state_active(
        self, make_update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_message
        upd = make_update(text="Alice")
        mock_store.get_state.return_value = {"awaiting": "register_name"}
        mock_store.save_state = AsyncMock()
        # Should call _step_register_name and save new state
        await handle_message(upd)
        mock_store.save_state.assert_awaited()

    @pytest.mark.asyncio
    async def test_routes_plain_text_to_chat_when_no_state(
        self, make_update, mock_store, mock_lux, message_exchange
    ):
        from app.services.handlers import handle_message
        upd = make_update(text="Tell me a joke")
        mock_store.get_state.return_value = None
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_store.get_active_session.return_value = "session-1"
        mock_lux.send_message = AsyncMock(return_value=message_exchange)
        await handle_message(upd)
        mock_lux.send_message.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_ignores_empty_message(self, mock_store, mock_lux):
        from app.services.handlers import handle_message
        upd = MagicMock()
        upd.message = None
        # Should not raise
        await handle_message(upd)


# ─── Callback query handler ───────────────────────────────────────────────────

class TestHandleCallbackQuery:
    @pytest.mark.asyncio
    async def test_activate_chat_saves_session(
        self, make_callback_update, mock_store, mock_lux, chat_list
    ):
        from app.services.handlers import handle_callback_query
        upd = make_callback_update("activate_chat:session-1")
        mock_lux.list_chats = AsyncMock(return_value=chat_list)
        await handle_callback_query(upd)
        mock_store.save_active_session.assert_awaited_once_with(
            upd.effective_user.id, "session-1"
        )

    @pytest.mark.asyncio
    async def test_delete_chat_calls_api(
        self, make_callback_update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_callback_query
        upd = make_callback_update("delete_chat:session-1")
        mock_lux.delete_chat = AsyncMock(return_value=None)
        mock_store.get_active_session.return_value = "session-2"
        await handle_callback_query(upd)
        mock_lux.delete_chat.assert_awaited_once_with(upd.effective_user.id, "session-1")

    @pytest.mark.asyncio
    async def test_delete_chat_clears_active_if_matches(
        self, make_callback_update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_callback_query
        upd = make_callback_update("delete_chat:session-1")
        mock_lux.delete_chat = AsyncMock(return_value=None)
        mock_store.get_active_session.return_value = "session-1"
        await handle_callback_query(upd)
        mock_store.clear_active_session.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_action_login_saves_login_state(
        self, make_callback_update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_callback_query
        upd = make_callback_update("action_login")
        await handle_callback_query(upd)
        mock_store.save_state.assert_awaited_once_with(
            upd.effective_user.id, {"awaiting": "login_email"}
        )

    @pytest.mark.asyncio
    async def test_action_register_saves_register_state(
        self, make_callback_update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_callback_query
        upd = make_callback_update("action_register")
        await handle_callback_query(upd)
        mock_store.save_state.assert_awaited_once_with(
            upd.effective_user.id, {"awaiting": "register_name"}
        )

    @pytest.mark.asyncio
    async def test_action_resend_code_calls_api(
        self, make_callback_update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_callback_query
        upd = make_callback_update("action_resend_code")
        mock_store.get_state.return_value = {"email": "alice@example.com"}
        mock_lux.resend_verification_code = AsyncMock(return_value={"message": "Sent."})
        await handle_callback_query(upd)
        mock_lux.resend_verification_code.assert_awaited_once_with("alice@example.com")

    @pytest.mark.asyncio
    async def test_action_resend_code_no_email_in_state(
        self, make_callback_update, mock_store, mock_lux
    ):
        from app.services.handlers import handle_callback_query
        upd = make_callback_update("action_resend_code")
        mock_store.get_state.return_value = {}
        await handle_callback_query(upd)
        upd.callback_query.edit_message_text.assert_awaited_once()
        text = upd.callback_query.edit_message_text.call_args[0][0]
        assert "email" in text.lower()
