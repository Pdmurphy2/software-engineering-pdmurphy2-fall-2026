"""App configuration, loaded from the environment (and `.env` locally)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. See CLAUDE.md's Secrets section for how to set these locally."""

    # Host development uses port 5433; Compose overrides this with the db service URL.
    database_url: str = "postgresql+psycopg://routeweather:routeweather@localhost:5433/routeweather"
    ors_api_key: str = ""
    # Development placeholder; deployments must supply their own signing secret.
    jwt_secret: str = "dev-only-insecure-secret-change-me"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
