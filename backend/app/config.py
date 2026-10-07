from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./eurojobmatch.db"
    jwt_secret: str = "dev-secret-change-me"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    frontend_origin: str = "http://localhost:3000"
    cookie_secure: bool = False

    google_client_id: str = ""

    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_countries: str = "gb,de,fr,nl,it,es,pl,at,be,ch"
    jooble_api_key: str = ""
    enable_arbeitnow: bool = True
    enable_remotive: bool = True
    ingest_interval_hours: int = 6
    job_ttl_days: int = 45

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "EuroJobMatch <no-reply@eurojobmatch.local>"

    run_scheduler: bool = True
    admin_emails: str = ""  # comma-separated

    # Claude (Phase 2 AI features). Empty key -> SDK falls back to ANTHROPIC_API_KEY env / `ant auth login`.
    anthropic_api_key: str = ""
    ai_model: str = "claude-opus-5-5"
    ai_tips_daily_limit: int = 20  # per user, protects the API bill

    # Autopilot (personal automation)
    timezone: str = "Europe/Paris"
    autopilot_hour: int = 7  # local time; pipeline runs after a fresh ingestion
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""  # only this chat may control the bot; empty -> bot replies with your chat id
    owner_email: str = ""  # account that receives Telegram notifications (default: first user)
    data_dir: str = "./data"  # stored CV PDFs (attached to email applications)

    # Deployment
    allow_registration: bool = True  # set false on a public server once your account exists
    cookie_path: str = "/auth"  # "/api/auth" when the API is served under /api behind Caddy
    upload_max_mb: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()
