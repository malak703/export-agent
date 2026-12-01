from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Export Intelligence"
    database_url: str = "postgresql+psycopg://export:export@localhost:5432/export"
    jwt_secret: str = "development-only-change-this-secret"
    admin_username: str = Field(default="admin", validation_alias=AliasChoices("ADMIN_USERNAME", "APP_LOGIN_USERNAME"))
    admin_password_hash: str = Field(default="", validation_alias=AliasChoices("ADMIN_PASSWORD_HASH", "APP_LOGIN_PASSWORD_HASH"))
    app_login_password_hash: str = ""
    app_login_username: str = ""
    app_base_url: str = "http://localhost"
    anthropic_api_key: str = ""
    model_fast: str = "claude-haiku-5-5"
    model_analysis: str = "claude-sonnet-5-5"
    model_strategy: str = "claude-sonnet-5-5"
    tavily_api_key: str = ""
    firecrawl_api_key: str = ""
    token_budget: int = 10_000_000
    max_upload_mb: int = 25
    max_upload_rows: int = 50_000
    max_rows_per_sheet: int = 100_000
    memory_soft_limit_mb: int = 512
    cors_origins: str = "http://localhost:3000"
    log_level: str = "INFO"

    @property
    def login_username(self) -> str:
        return self.admin_username or self.app_login_username or "admin"

    @property
    def login_password_hash(self) -> str:
        return self.admin_password_hash or self.app_login_password_hash

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
