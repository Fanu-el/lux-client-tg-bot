"""Tests for all Telegram message/command/callback handlers."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ─── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
def mock_lux():
    """Patch lux in every feature module simultaneously."""
    with patch("app.handlers.auth.lux") as a, \
         patch("app.handlers.chat.lux") as c, \
         patch("app.handlers.profile.lux") as p:
        # Yield a single unified mock so tests can configure it once
        unified = MagicMock()
        a.register = unified.register = AsyncMock()
        a.login = unified.login = AsyncMock()
        a.verify_email = unified.verify_email = AsyncMock()
        a.forgot_password = unified.forgot_password = AsyncMock()
        a.reset_password = unified.reset_password = AsyncMock()
        a.resend_verification_code = unified.resend_verification_code = AsyncMock()
        a.get_me = unified.get_me = AsyncMock()
        c.create_chat = unified.create_chat = AsyncMock()
        c.list_chats = unified.list_chats = AsyncMock()
        c.delete_chat = unified.delete_chat = AsyncMock()
        c.rename_chat = unified.rename_chat = AsyncMock()
        c.send_message = unified.send_message = AsyncMock()
        p.get_me = unified.get_me
        p.update_profile = unified.update_profile = AsyncMock()
        # Keep module-level refs in sync
        import app.handlers.auth as _auth
        import app.handlers.chat as _chat
        import app.handlers.profile as _profile
        _auth.lux = a
        _chat.lux = c
        _profile.lux = p
        yield unified


@pytest.fixture
def mock_store():
    """Patch token_store in every handler module simultaneously."""
    targets = [
        "app.handlers.auth.token_store",
        "app.handlers.chat.token_store",
        "app.handlers.profile.token_store",
        "app.handlers.llm.token_store",
        "app.handlers.router.token_store",
        "app.handlers.common.token_store",
    ]
    patchers = [patch(t) for t in targets]
    mocks = [p.start() for p in patchers]

    # Configure the first mock (auth) as the canonical one tests assert against;
    # sync all others to the same AsyncMock methods
    m = mocks[0]
    m.get_tokens = AsyncMock(return_value=None)
    m.save_tokens = AsyncMock()
    m.clear_tokens = AsyncMock()
    m.get_state = AsyncMock(return_value=None)
    m.save_state = AsyncMock()
    m.clear_state = AsyncMock()
    m.get_active_session = AsyncMock(return_value=None)
    m.save_active_session = AsyncMock()
    m.clear_active_session = AsyncMock()
    m.get_llm_model = AsyncMock(return_value="gemini/gemini-2.5-flash")
    m.save_llm_model = AsyncMock()

    for other in mocks[1:]:
        other.get_tokens = m.get_tokens
        other.save_tokens = m.save_tokens
        other.clear_tokens = m.clear_tokens
        other.get_state = m.get_state
        other.save_state = m.save_state
        other.clear_state = m.clear_state
        other.get_active_session = m.get_active_session
        other.save_active_session = m.save_active_session
        other.clear_active_session = m.clear_active_session
        other.get_llm_model = m.get_llm_model
        other.save_llm_model = m.save_llm_model

    yield m

    for p in patchers:
        p.stop()


# ─── /start ──────────────────────────────────────────────────────────────────

class TestHandleStart:
    @pytest.mark.asyncio
    async def test_start_logged_out_shows_login_register_buttons(self, update, mock_store, mock_lux):
        from app.handlers.router import handle_start
        mock_store.get_tokens.return_value = None
        await handle_start(update)
        update.message.reply_text.assert_awaited_once()
        keyboard = update.message.reply_text.call_args[1]["reply_markup"]
        datas = [b.callback_data for row in keyboard.inline_keyboard for b in row]
        assert "action_login" in datas
        assert "action_register" in datas

    @pytest.mark.asyncio
    async def test_start_logged_in_shows_welcome_back(self, update, mock_store, mock_lux):
        from app.handlers.router import handle_start
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        await handle_start(update)
        text = update.message.reply_text.call_args[0][0]
        assert "Welcome back" in text

    @pytest.mark.asyncio
    async def test_start_greets_user_by_first_name(self, make_update, mock_store, mock_lux):
        from app.handlers.router import handle_start
        mock_store.get_tokens.return_value = None
        upd = make_update(text="/start", first_name="Bob")
        await handle_start(upd)
        assert "Bob" in upd.message.reply_text.call_args[0][0]


# ─── /help ───────────────────────────────────────────────────────────────────

class TestHandleHelp:
    @pytest.mark.asyncio
    async def test_help_contains_all_commands(self, update, mock_store, mock_lux):
        from app.handlers.router import handle_help
        await handle_help(update)
        text = update.message.reply_text.call_args[0][0]
        for cmd in ["/register", "/login", "/logout", "/me", "/newchat", "/chats", "/deletechat"]:
            assert cmd in text


# ─── /login ──────────────────────────────────────────────────────────────────

class TestHandleLogin:
    @pytest.mark.asyncio
    async def test_login_saves_state_and_asks_for_email(self, update, mock_store, mock_lux):
        from app.handlers.auth import handle_login
        await handle_login(update)
        mock_store.save_state.assert_awaited_once_with(
            update.effective_user.id, {"awaiting": "login_email"}
        )
        assert "email" in update.message.reply_text.call_args[0][0].lower()


# ─── /register ───────────────────────────────────────────────────────────────

class TestHandleRegister:
    @pytest.mark.asyncio
    async def test_register_saves_state_and_asks_for_name(self, update, mock_store, mock_lux):
        from app.handlers.auth import handle_register
        await handle_register(update)
        mock_store.save_state.assert_awaited_once_with(
            update.effective_user.id, {"awaiting": "register_name"}
        )
        assert "name" in update.message.reply_text.call_args[0][0].lower()


# ─── /logout ─────────────────────────────────────────────────────────────────

class TestHandleLogout:
    @pytest.mark.asyncio
    async def test_logout_clears_all_storage(self, update, mock_store, mock_lux):
        from app.handlers.auth import handle_logout
        await handle_logout(update)
        mock_store.clear_tokens.assert_awaited_once_with(update.effective_user.id)
        mock_store.clear_state.assert_awaited_once_with(update.effective_user.id)
        mock_store.clear_active_session.assert_awaited_once_with(update.effective_user.id)

    @pytest.mark.asyncio
    async def test_logout_sends_farewell_message(self, update, mock_store, mock_lux):
        from app.handlers.auth import handle_logout
        await handle_logout(update)
        assert "logged out" in update.message.reply_text.call_args[0][0].lower()


# ─── /me ─────────────────────────────────────────────────────────────────────

class TestHandleMe:
    @pytest.mark.asyncio
    async def test_me_not_logged_in(self, update, mock_store, mock_lux):
        from app.handlers.profile import handle_me
        mock_store.get_tokens.return_value = None
        await handle_me(update)
        assert "not logged in" in update.message.reply_text.call_args[0][0].lower()

    @pytest.mark.asyncio
    async def test_me_shows_user_info(self, update, mock_store, mock_lux):
        from app.handlers.profile import handle_me
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_lux.get_me = AsyncMock(return_value={"name": "Alice", "email": "alice@example.com", "role": "user"})
        import app.handlers.profile as _p; _p.lux.get_me = mock_lux.get_me
        await handle_me(update)
        text = update.message.reply_text.call_args[0][0]
        assert "Alice" in text and "alice@example.com" in text

    @pytest.mark.asyncio
    async def test_me_shows_error_on_api_failure(self, update, mock_store, mock_lux):
        from app.handlers.profile import handle_me
        from app.services.lux_client import LuxApiError
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        import app.handlers.profile as _p; _p.lux.get_me = AsyncMock(side_effect=LuxApiError("Unauthorized"))
        await handle_me(update)
        assert "Unauthorized" in update.message.reply_text.call_args[0][0]


# ─── /newchat ────────────────────────────────────────────────────────────────

class TestHandleNewChat:
    @pytest.mark.asyncio
    async def test_newchat_not_logged_in(self, update, mock_store, mock_lux):
        from app.handlers.chat import handle_new_chat
        mock_store.get_tokens.return_value = None
        await handle_new_chat(update)
        assert "not logged in" in update.message.reply_text.call_args[0][0].lower()

    @pytest.mark.asyncio
    async def test_newchat_creates_session_and_saves_it(self, update, mock_store, mock_lux, chat_session):
        from app.handlers.chat import handle_new_chat
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        import app.handlers.chat as _c; _c.lux.create_chat = AsyncMock(return_value=chat_session)
        await handle_new_chat(update)
        mock_store.save_active_session.assert_awaited_once_with(update.effective_user.id, "session-1")
        assert "My Chat" in update.message.reply_text.call_args[0][0]


# ─── /chats ──────────────────────────────────────────────────────────────────

class TestHandleListChats:
    @pytest.mark.asyncio
    async def test_list_chats_not_logged_in(self, update, mock_store, mock_lux):
        from app.handlers.chat import handle_list_chats
        mock_store.get_tokens.return_value = None
        await handle_list_chats(update)
        assert "not logged in" in update.message.reply_text.call_args[0][0].lower()

    @pytest.mark.asyncio
    async def test_list_chats_empty(self, update, mock_store, mock_lux):
        from app.handlers.chat import handle_list_chats
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        import app.handlers.chat as _c; _c.lux.list_chats = AsyncMock(return_value=[])
        await handle_list_chats(update)
        assert "no chat sessions" in update.message.reply_text.call_args[0][0].lower()

    @pytest.mark.asyncio
    async def test_list_chats_shows_inline_buttons(self, update, mock_store, mock_lux, chat_list):
        from app.handlers.chat import handle_list_chats
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_store.get_active_session.return_value = "session-1"
        import app.handlers.chat as _c; _c.lux.list_chats = AsyncMock(return_value=chat_list)
        await handle_list_chats(update)
        keyboard = update.message.reply_text.call_args[1]["reply_markup"]
        datas = [b.callback_data for row in keyboard.inline_keyboard for b in row]
        assert "activate_chat:session-1" in datas
        assert "activate_chat:session-2" in datas

    @pytest.mark.asyncio
    async def test_list_chats_marks_active_with_checkmark(self, update, mock_store, mock_lux, chat_list):
        from app.handlers.chat import handle_list_chats
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_store.get_active_session.return_value = "session-1"
        import app.handlers.chat as _c; _c.lux.list_chats = AsyncMock(return_value=chat_list)
        await handle_list_chats(update)
        keyboard = update.message.reply_text.call_args[1]["reply_markup"]
        labels = [b.text for row in keyboard.inline_keyboard for b in row]
        assert any("✅" in lbl for lbl in labels)


# ─── /deletechat ─────────────────────────────────────────────────────────────

class TestHandleDeleteChat:
    @pytest.mark.asyncio
    async def test_deletechat_not_logged_in(self, update, mock_store, mock_lux):
        from app.handlers.chat import handle_delete_chat
        mock_store.get_tokens.return_value = None
        await handle_delete_chat(update)
        assert "not logged in" in update.message.reply_text.call_args[0][0].lower()

    @pytest.mark.asyncio
    async def test_deletechat_no_sessions(self, update, mock_store, mock_lux):
        from app.handlers.chat import handle_delete_chat
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        import app.handlers.chat as _c; _c.lux.list_chats = AsyncMock(return_value=[])
        await handle_delete_chat(update)
        assert "no chat sessions" in update.message.reply_text.call_args[0][0].lower()

    @pytest.mark.asyncio
    async def test_deletechat_shows_trash_buttons(self, update, mock_store, mock_lux, chat_list):
        from app.handlers.chat import handle_delete_chat
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        import app.handlers.chat as _c; _c.lux.list_chats = AsyncMock(return_value=chat_list)
        await handle_delete_chat(update)
        keyboard = update.message.reply_text.call_args[1]["reply_markup"]
        datas = [b.callback_data for row in keyboard.inline_keyboard for b in row]
        assert "delete_chat:session-1" in datas and "delete_chat:session-2" in datas


# ─── Register steps ───────────────────────────────────────────────────────────

class TestRegisterSteps:
    @pytest.mark.asyncio
    async def test_step_name_advances_state(self, make_update, mock_store, mock_lux):
        from app.handlers.auth import step_register_name
        upd = make_update(text="Alice")
        state = {"awaiting": "register_name"}
        await step_register_name(upd, state)
        saved = mock_store.save_state.call_args[0][1]
        assert saved["awaiting"] == "register_email" and saved["name"] == "Alice"

    @pytest.mark.asyncio
    async def test_step_name_empty_stays(self, make_update, mock_store, mock_lux):
        from app.handlers.auth import step_register_name
        upd = make_update(text="   "); upd.message.text = "   "
        await step_register_name(upd, {"awaiting": "register_name"})
        mock_store.save_state.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_step_email_invalid_does_not_advance(self, make_update, mock_store, mock_lux):
        from app.handlers.auth import step_register_email
        upd = make_update(text="notanemail")
        await step_register_email(upd, {"awaiting": "register_email", "name": "Alice"})
        mock_store.save_state.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_step_email_valid_advances(self, make_update, mock_store, mock_lux):
        from app.handlers.auth import step_register_email
        upd = make_update(text="alice@example.com")
        await step_register_email(upd, {"awaiting": "register_email", "name": "Alice"})
        saved = mock_store.save_state.call_args[0][1]
        assert saved["awaiting"] == "register_password" and saved["email"] == "alice@example.com"

    @pytest.mark.asyncio
    async def test_step_password_too_short(self, make_update, mock_store, mock_lux):
        from app.handlers.auth import step_register_password
        import app.handlers.auth as _a; _a.lux.register = AsyncMock()
        upd = make_update(text="short")
        await step_register_password(upd, {"awaiting": "register_password", "name": "Alice", "email": "alice@example.com"})
        _a.lux.register.assert_not_called()

    @pytest.mark.asyncio
    async def test_step_password_calls_api_and_advances(self, make_update, mock_store, mock_lux):
        from app.handlers.auth import step_register_password
        import app.handlers.auth as _a; _a.lux.register = AsyncMock(return_value={"message": "Sent."})
        upd = make_update(text="securepassword")
        await step_register_password(upd, {"awaiting": "register_password", "name": "Alice", "email": "alice@example.com"})
        _a.lux.register.assert_awaited_once_with("Alice", "alice@example.com", "securepassword")
        assert mock_store.save_state.call_args[0][1]["awaiting"] == "verify_email_code"

    @pytest.mark.asyncio
    async def test_step_password_clears_state_on_error(self, make_update, mock_store, mock_lux):
        from app.handlers.auth import step_register_password
        from app.services.lux_client import LuxApiError
        import app.handlers.auth as _a; _a.lux.register = AsyncMock(side_effect=LuxApiError("Email already registered"))
        upd = make_update(text="securepassword")
        await step_register_password(upd, {"awaiting": "register_password", "name": "Alice", "email": "alice@example.com"})
        mock_store.clear_state.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_step_verify_email_saves_tokens(self, make_update, mock_store, mock_lux, token_response):
        from app.handlers.auth import step_verify_email_code
        import app.handlers.auth as _a; _a.lux.verify_email = AsyncMock(return_value=token_response)
        upd = make_update(text="123456")
        await step_verify_email_code(upd, {"awaiting": "verify_email_code", "email": "alice@example.com"})
        mock_store.save_tokens.assert_awaited_once_with(upd.effective_user.id, "access-abc", "refresh-xyz")
        mock_store.clear_state.assert_awaited_once()


# ─── Login steps ─────────────────────────────────────────────────────────────

class TestLoginSteps:
    @pytest.mark.asyncio
    async def test_step_login_email_invalid_stays(self, make_update, mock_store, mock_lux):
        from app.handlers.auth import step_login_email
        upd = make_update(text="notvalid")
        await step_login_email(upd, {"awaiting": "login_email"})
        mock_store.save_state.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_step_login_email_valid_advances(self, make_update, mock_store, mock_lux):
        from app.handlers.auth import step_login_email
        upd = make_update(text="alice@example.com")
        await step_login_email(upd, {"awaiting": "login_email"})
        saved = mock_store.save_state.call_args[0][1]
        assert saved["awaiting"] == "login_password" and saved["email"] == "alice@example.com"

    @pytest.mark.asyncio
    async def test_step_login_password_saves_tokens(self, make_update, mock_store, mock_lux, token_response):
        from app.handlers.auth import step_login_password
        import app.handlers.auth as _a; _a.lux.login = AsyncMock(return_value=token_response)
        upd = make_update(text="mypassword")
        await step_login_password(upd, {"awaiting": "login_password", "email": "alice@example.com"})
        mock_store.save_tokens.assert_awaited_once_with(upd.effective_user.id, "access-abc", "refresh-xyz")
        mock_store.clear_state.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_step_login_password_clears_state_on_error(self, make_update, mock_store, mock_lux):
        from app.handlers.auth import step_login_password
        from app.services.lux_client import LuxApiError
        import app.handlers.auth as _a; _a.lux.login = AsyncMock(side_effect=LuxApiError("Incorrect email or password"))
        upd = make_update(text="wrongpass")
        await step_login_password(upd, {"awaiting": "login_password", "email": "alice@example.com"})
        mock_store.clear_state.assert_awaited_once()
        calls = upd.message.reply_text.call_args_list
        assert any("Incorrect" in (c[0][0] if c[0] else "") for c in calls)


# ─── Chat message flow ────────────────────────────────────────────────────────

class TestChatMessageFlow:
    @pytest.mark.asyncio
    async def test_chat_prompts_login_when_not_logged_in(self, make_update, mock_store, mock_lux):
        from app.handlers.chat import handle_chat_message
        upd = make_update(text="Hello AI")
        mock_store.get_tokens.return_value = None
        await handle_chat_message(upd)
        assert "logged in" in upd.message.reply_text.call_args[0][0].lower()

    @pytest.mark.asyncio
    async def test_chat_auto_creates_session_when_none_active(self, make_update, mock_store, mock_lux, chat_session, message_exchange):
        from app.handlers.chat import handle_chat_message
        import app.handlers.chat as _c
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_store.get_active_session.return_value = None
        _c.lux.create_chat = AsyncMock(return_value=chat_session)
        _c.lux.send_message = AsyncMock(return_value=message_exchange)
        upd = make_update(text="Hello AI")
        await handle_chat_message(upd)
        _c.lux.create_chat.assert_awaited_once()
        mock_store.save_active_session.assert_awaited_once_with(upd.effective_user.id, "session-1")

    @pytest.mark.asyncio
    async def test_chat_sends_message_and_replies(self, make_update, mock_store, mock_lux, message_exchange):
        from app.handlers.chat import handle_chat_message
        import app.handlers.chat as _c
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_store.get_active_session.return_value = "session-1"
        _c.lux.send_message = AsyncMock(return_value=message_exchange)
        upd = make_update(text="Hello AI")
        await handle_chat_message(upd)
        _c.lux.send_message.assert_awaited_once_with(
            upd.effective_user.id, "session-1", "Hello AI", llm_model="gemini/gemini-2.5-flash"
        )
        # Response is delivered via edit_text on the thinking placeholder
        upd.message.reply_text.assert_awaited()  # thinking placeholder was sent
        edit_calls = upd.message.reply_text.return_value.edit_text.call_args_list
        assert any("Hi there" in str(c) for c in edit_calls)

    @pytest.mark.asyncio
    async def test_chat_clears_session_on_not_found_error(self, make_update, mock_store, mock_lux):
        from app.handlers.chat import handle_chat_message
        from app.services.lux_client import LuxApiError
        import app.handlers.chat as _c
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_store.get_active_session.return_value = "session-old"
        _c.lux.send_message = AsyncMock(side_effect=LuxApiError("Session not found"))
        upd = make_update(text="Hello")
        await handle_chat_message(upd)
        mock_store.clear_active_session.assert_awaited_once()


# ─── handle_message router ────────────────────────────────────────────────────

class TestHandleMessageRouter:
    @pytest.mark.asyncio
    async def test_routes_start_command(self, make_update, mock_store, mock_lux):
        from app.handlers.router import handle_message
        upd = make_update(text="/start")
        mock_store.get_tokens.return_value = None
        await handle_message(upd)
        upd.message.reply_text.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_routes_unknown_command(self, make_update, mock_store, mock_lux):
        from app.handlers.router import handle_message
        upd = make_update(text="/unknown_command_xyz")
        mock_store.get_state.return_value = None
        await handle_message(upd)
        assert "Unknown command" in upd.message.reply_text.call_args[0][0]

    @pytest.mark.asyncio
    async def test_routes_to_state_machine_when_state_active(self, make_update, mock_store, mock_lux):
        from app.handlers.router import handle_message
        upd = make_update(text="Alice")
        mock_store.get_state.return_value = {"awaiting": "register_name"}
        await handle_message(upd)
        mock_store.save_state.assert_awaited()

    @pytest.mark.asyncio
    async def test_routes_plain_text_to_chat_when_no_state(self, make_update, mock_store, mock_lux, message_exchange):
        from app.handlers.router import handle_message
        import app.handlers.chat as _c
        upd = make_update(text="Tell me a joke")
        mock_store.get_state.return_value = None
        mock_store.get_tokens.return_value = {"access_token": "abc", "refresh_token": "xyz"}
        mock_store.get_active_session.return_value = "session-1"
        _c.lux.send_message = AsyncMock(return_value=message_exchange)
        await handle_message(upd)
        _c.lux.send_message.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_ignores_empty_message(self, mock_store, mock_lux):
        from app.handlers.router import handle_message
        upd = MagicMock(); upd.message = None
        await handle_message(upd)  # Should not raise


# ─── Callback query handler ───────────────────────────────────────────────────

class TestHandleCallbackQuery:
    @pytest.mark.asyncio
    async def test_activate_chat_saves_session(self, make_callback_update, mock_store, mock_lux, chat_list):
        from app.handlers.router import handle_callback_query
        import app.handlers.chat as _c; _c.lux.list_chats = AsyncMock(return_value=chat_list)
        upd = make_callback_update("activate_chat:session-1")
        await handle_callback_query(upd)
        mock_store.save_active_session.assert_awaited_once_with(upd.effective_user.id, "session-1")

    @pytest.mark.asyncio
    async def test_delete_chat_calls_api(self, make_callback_update, mock_store, mock_lux):
        from app.handlers.router import handle_callback_query
        import app.handlers.chat as _c; _c.lux.delete_chat = AsyncMock(return_value=None)
        mock_store.get_active_session.return_value = "session-2"
        upd = make_callback_update("delete_chat:session-1")
        await handle_callback_query(upd)
        _c.lux.delete_chat.assert_awaited_once_with(upd.effective_user.id, "session-1")

    @pytest.mark.asyncio
    async def test_delete_chat_clears_active_if_matches(self, make_callback_update, mock_store, mock_lux):
        from app.handlers.router import handle_callback_query
        import app.handlers.chat as _c; _c.lux.delete_chat = AsyncMock(return_value=None)
        mock_store.get_active_session.return_value = "session-1"
        upd = make_callback_update("delete_chat:session-1")
        await handle_callback_query(upd)
        mock_store.clear_active_session.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_action_login_saves_login_state(self, make_callback_update, mock_store, mock_lux):
        from app.handlers.router import handle_callback_query
        upd = make_callback_update("action_login")
        await handle_callback_query(upd)
        mock_store.save_state.assert_awaited_once_with(upd.effective_user.id, {"awaiting": "login_email"})

    @pytest.mark.asyncio
    async def test_action_register_saves_register_state(self, make_callback_update, mock_store, mock_lux):
        from app.handlers.router import handle_callback_query
        upd = make_callback_update("action_register")
        await handle_callback_query(upd)
        mock_store.save_state.assert_awaited_once_with(upd.effective_user.id, {"awaiting": "register_name"})

    @pytest.mark.asyncio
    async def test_action_resend_code_calls_api(self, make_callback_update, mock_store, mock_lux):
        from app.handlers.router import handle_callback_query
        import app.handlers.auth as _a; _a.lux.resend_verification_code = AsyncMock(return_value={"message": "Sent."})
        mock_store.get_state.return_value = {"email": "alice@example.com"}
        upd = make_callback_update("action_resend_code")
        await handle_callback_query(upd)
        _a.lux.resend_verification_code.assert_awaited_once_with("alice@example.com")

    @pytest.mark.asyncio
    async def test_action_resend_code_no_email_in_state(self, make_callback_update, mock_store, mock_lux):
        from app.handlers.router import handle_callback_query
        mock_store.get_state.return_value = {}
        upd = make_callback_update("action_resend_code")
        await handle_callback_query(upd)
        text = upd.callback_query.edit_message_text.call_args[0][0]
        assert "email" in text.lower()
