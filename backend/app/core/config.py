from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "CloudHawk"
    app_version: str = "1.0.0"
    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./cloudhawk_dev.db"
    seed_demo_data: bool = False
    enable_collector: bool = False
    prometheus_url: str = "http://prometheus:9090"
    monitored_targets: str = ""          # "name|container|url,name|container|url"; empty -> built-in demo targets
    workload_admin_token: str = ""
    recovery_agent_url: str = ""
    recovery_agent_token: str = ""
    collection_interval_seconds: int = 10
    model_dir: str = "./models"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
