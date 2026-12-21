import os
from dataclasses import dataclass

DEVELOPMENT_SECRETS = {"", "sentinel-development-key-change-me", "replace_with_a_long_random_secret"}


def _integer(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise RuntimeError(f"{name} doit être un entier.") from exc
    if value < 1:
        raise RuntimeError(f"{name} doit être supérieur à zéro.")
    return value


@dataclass(frozen=True)
class Settings:
    environment: str
    secret_key: str
    access_token_expire_minutes: int
    refresh_token_expire_days: int
    allowed_origins: tuple[str, ...]
    login_max_attempts: int
    login_window_minutes: int
    monitoring_interval_minutes: int


def load_settings() -> Settings:
    environment = ("production" if os.getenv("VERCEL") else os.getenv("ENVIRONMENT", "development")).strip().lower()
    secret = os.getenv("SENTINEL_SECRET_KEY", "")
    if environment == "production" and (len(secret) < 32 or secret in DEVELOPMENT_SECRETS):
        raise RuntimeError("SENTINEL_SECRET_KEY doit contenir au moins 32 caractères aléatoires en production.")
    if not secret:
        if environment != "development":
            raise RuntimeError("SENTINEL_SECRET_KEY est obligatoire hors développement.")
        secret = "local-only-insecure-key-do-not-deploy"
    origins = tuple(origin.strip() for origin in os.getenv("ALLOWED_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000").split(",") if origin.strip())
    if environment == "production" and (not origins or "*" in origins):
        raise RuntimeError("ALLOWED_ORIGINS doit contenir des origines explicites en production.")
    return Settings(environment, secret, _integer("ACCESS_TOKEN_EXPIRE_MINUTES", 15), _integer("REFRESH_TOKEN_EXPIRE_DAYS", 7), origins, _integer("LOGIN_MAX_ATTEMPTS", 5), _integer("LOGIN_WINDOW_MINUTES", 15), _integer("MONITORING_INTERVAL_MINUTES", 60))


settings = load_settings()
