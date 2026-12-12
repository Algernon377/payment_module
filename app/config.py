from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_key: str = Field(min_length=1)
    database_url: str
    rabbit_url: str

    log_level: str = "INFO"
    db_pool_size: int = 10

    outbox_poll_interval_seconds: float = 1.0
    outbox_batch_size: int = 50

    max_attempts: int = 3
    retry_base_delay_seconds: int = 5
    consumer_prefetch: int = 10

    webhook_timeout_seconds: float = 5.0


settings = Settings()
