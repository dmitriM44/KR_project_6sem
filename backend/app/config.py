# file: backend/app/config.py
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    nats_url: str = "nats://nats:4222"
    database_url: str = (
        "postgresql+asyncpg://docflow:docflow@postgres:5432/docflow"
    )
    upload_dir: str = "uploads"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
