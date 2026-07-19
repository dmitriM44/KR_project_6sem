# file: backend/app/config.py
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    nats_url: str = "nats://nats:4222"
    database_url: str = (
        "postgresql+asyncpg://docflow:docflow@postgres:5432/docflow"
    )
    upload_dir: str = "uploads"
    secret_key: str = "dev-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    cors_origins: str = "http://localhost:3000,http://localhost:5173,http://localhost:8000"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
