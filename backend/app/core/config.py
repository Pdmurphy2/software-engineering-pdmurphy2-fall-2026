"""App configuration, loaded from the environment (and `.env` locally)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. See CLAUDE.md's Secrets section for how to set these locally."""

    # Default matches running the app directly on the host against the
    # docker-compose db service's host-mapped port (5433); docker-compose.yml
    # overrides this for the containerized api service, which reaches the
    # db by its service name instead ("db:5432").
    database_url: str = "postgresql+psycopg://routeweather:routeweather@localhost:5433/routeweather"
    ors_api_key: str = ""
    # Signs the session JWT (design.md §10) -- this default is fine for a
    # single-dev course project, but real deployment would need a real
    # secret in .env, never this placeholder.
    jwt_secret: str = "dev-only-insecure-secret-change-me"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
