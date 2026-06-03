"""
Compatibility shim — re-exports from the refactored handlers package.
New code should import directly from app.handlers.
"""
from app.handlers.router import (  # noqa: F401
    handle_message,
    handle_callback_query,
    handle_start,
    handle_menu,
    handle_help,
    _handle_step,
    _handle_chat_message_compat as _handle_chat_message,
)
from app.handlers.auth import (  # noqa: F401
    handle_login,
    handle_register,
    handle_logout,
    step_register_name as _step_register_name,
    step_register_email as _step_register_email,
    step_register_password as _step_register_password,
    step_verify_email_code as _step_verify_email_code,
    step_login_email as _step_login_email,
    step_login_password as _step_login_password,
    step_forgot_email as _step_forgot_email,
    step_reset_code as _step_reset_code,
    step_reset_new_password as _step_reset_new_password,
)
from app.handlers.chat import (  # noqa: F401
    handle_new_chat,
    handle_list_chats,
    handle_delete_chat,
    handle_rename_chat,
    step_rename_chat as _step_rename_chat,
)
from app.handlers.profile import (  # noqa: F401
    handle_me,
    handle_edit_profile,
    step_edit_profile_name as _step_edit_profile_name,
)
from app.handlers.llm import handle_model  # noqa: F401
from app.handlers.common import LLM_MODELS, MODEL_ID_TO_LABEL as _MODEL_ID_TO_LABEL  # noqa: F401
from app.services import token_store  # noqa: F401
