"""Application settings loaded from environment or .env."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration settings for rageval."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    LANGCHAIN_TRACING_V2: str = "false"
    LANGCHAIN_API_KEY: str = ""
    LANGCHAIN_PROJECT: str = ""
    RAGEVAL_DATA_DIR: str = "data"
    RAGEVAL_RUNS_DIR: str = "runs"
    DEEPEVAL_TELEMETRY_OPT_OUT: str = "YES"
    GENERATOR_MODEL: str = "deepseek-v4-pro" 
    JUDGE_MODEL: str = "deepseek-flash"


settings = Settings()
