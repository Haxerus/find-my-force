from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="FMF_")

    # Auth
    admin_api_key: str

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list[str] = ["*"]

    # Data
    hdf5_path: str = "RadComDynamic.hdf5"
    scenario_path: str = "scenarios/default.json"

    # Simulation
    tick_interval_seconds: float = 2.0
    observation_buffer_max: int = 50000

    # Rate limiting
    rate_limit_per_minute: int = 120
    rate_limit_submissions_per_minute: int = 60

    # Security
    max_request_size_bytes: int = 1_048_576  # 1MB
    max_batch_size: int = 100
