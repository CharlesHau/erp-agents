from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ERP_")

    database_url: str = "postgresql+psycopg://erp:erp@localhost:5432/erp"
    test_database_url: str = "postgresql+psycopg://erp:erp@localhost:5432/erp_test"


def get_settings() -> Settings:
    return Settings()
