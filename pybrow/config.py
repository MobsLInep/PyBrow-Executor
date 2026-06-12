from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PYBROW_", env_file=".env", extra="ignore")

    environment: str = "development"
    api_auth_token: str = "test-token"
    database_url: str = "sqlite+aiosqlite:///./pybrow.db"
    nats_url: str = "nats://localhost:4222"
    execution_subject: str = "executions.requested"
    results_subject: str = "executions.completed"
    sandbox_image: str = "pybrow-python-runner:latest"
    sandbox_runtime: str = "runsc"
    sandbox_backend: str = "local"
    max_cpu_millis: int = Field(default=500, ge=10)
    max_memory_mb: int = Field(default=256, ge=16)
    max_timeout_seconds: int = Field(default=10, ge=1)
    max_output_bytes: int = Field(default=1_000_000, ge=1024)
    worker_concurrency: int = Field(default=4, ge=1)


@lru_cache
def get_settings() -> Settings:
    return Settings()

