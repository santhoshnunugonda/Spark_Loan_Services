import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DEV_JWT_SECRET = "team-sparx-dev-secret-change-in-prod"
DEFAULT_DEV_WEBHOOK_SECRET = "dev-webhook-hmac-secret"
IS_VERCEL = bool(os.getenv("VERCEL"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "production" if IS_VERCEL else "development"
    database_url: str = f"sqlite:///{(BASE_DIR / 'loan_servicing.db').as_posix()}"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3:8b"
    llm_timeout_seconds: int = 15

    jwt_secret: str = DEFAULT_DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    payment_webhook_secret: str = DEFAULT_DEV_WEBHOOK_SECRET
    cron_secret: str = ""

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # Vercel Functions cap request payloads at 4.5 MB
    max_upload_bytes: int = 4 * 1024 * 1024  # 4 MiB
    login_rate_limit_max_attempts: int = 10
    login_rate_limit_window_seconds: int = 60

    enable_scheduler: bool = False
    seed_demo_data: bool = True
    reports_dir: str = "/tmp/generated_reports" if IS_VERCEL else str(BASE_DIR / "generated_reports")
    documents_dir: str = str(BASE_DIR / "documents")


settings = Settings()


def validate_runtime_security(cfg: Settings | None = None) -> None:
    """Reject insecure defaults when running in production."""
    target = cfg or settings
    if target.app_env.strip().lower() == "production":
        if not target.jwt_secret or target.jwt_secret == DEFAULT_DEV_JWT_SECRET or len(target.jwt_secret) < 32:
            raise RuntimeError("Production startup blocked: JWT_SECRET must be set to a strong >=32-char secret.")
        if not target.payment_webhook_secret or target.payment_webhook_secret == DEFAULT_DEV_WEBHOOK_SECRET:
            raise RuntimeError("Production startup blocked: PAYMENT_WEBHOOK_SECRET must be overridden.")
        if "*" in target.cors_origins:
            raise RuntimeError("Production startup blocked: wildcard '*' is not allowed in CORS_ORIGINS.")
