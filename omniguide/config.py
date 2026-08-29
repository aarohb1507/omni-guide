"""Application configuration settings for OmniGuide."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """OmniGuide system configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application settings
    APP_NAME: str = "OmniGuide"
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"

    # LLM settings
    OPENAI_API_KEY: str = Field(default="", description="OpenAI API key")
    LLM_MODEL: str = Field(default="gpt-4o-mini", description="LLM model identifier")
    LLM_TEMPERATURE: float = Field(default=0.0, description="Temperature for deterministic outputs")
    MAX_PARSE_RETRIES: int = Field(default=2, description="Max retries on structured output parse failure")

    # Business policy thresholds
    RETURN_WINDOW_DAYS: int = Field(default=30, description="Return window in days")
    AUTO_REFUND_LIMIT_USD: float = Field(
        default=100.0, description="Refund amount requiring human escalation if exceeded"
    )

    # Persistence
    DATABASE_URL: str = Field(default="sqlite:///./omniguide.db", description="Database connection URL")
    REDIS_URL: str = Field(default="redis://localhost:6379/0", description="Redis connection URL for idempotency")


settings = Settings()
