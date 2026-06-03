from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )

    telegram_token: str
    lux_api_base_url: str
    redis_url: str = "redis://localhost:6379/0"
    webhook_url: Optional[str] = None
    webhook_path: str = "/webhook"


settings = Settings()
