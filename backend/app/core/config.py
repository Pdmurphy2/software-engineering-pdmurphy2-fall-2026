from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # default matches running the app directly on the host against the
    # docker-compose db service's host-mapped port (5433); docker-compose.yml
    # overrides this for the containerized api service, which reaches the
    # db by its service name instead ("db:5432")
    database_url: str = "postgresql+psycopg://routeweather:routeweather@localhost:5433/routeweather"
    ors_api_key: str = ""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
