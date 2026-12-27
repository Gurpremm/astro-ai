"""Centralized environment-driven application settings (single source of truth)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_DIR = Path(__file__).resolve().parent.parent
_DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"


class Settings(BaseSettings):
    """Application settings loaded from environment variables and root .env file."""

    model_config = SettingsConfigDict(
        env_file=str(_ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Brand, Domain & Commercial Settings (NEVER hardcode in templates, PDFs, or UI)
    brand_name: str = "VedicTimeDemo"
    domain: str = "demo.example.com"
    app_base_url: str = "http://localhost:8000"
    support_email: str = "support@demo.example.com"

    manglik_price_usd: int = 19
    daily_founding_price_usd: int = 19
    daily_renewal_price_usd: int = 29

    # LLM Provider Configuration (server-side only; never browser BYOK)
    llm_provider: str = "openai"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    daily_llm_spend_cap_usd: float = 5.0

    # Ephemeris & Runtime Safety
    environment: str = "development"  # development | test | production
    ephemeris_backend: str = "nasa"
    ephemeris_credit: str = (
        "Astronomical calculations use public-domain JPL DE440s ephemeris data; "
        "not affiliated with NASA."
    )

    # Auth & Session Cookies
    session_secret: str = "dev-only-insecure-secret-change-in-production-0123456789"
    session_cookie_name: str = "vt_session"
    session_ttl_days: int = 30
    magic_link_ttl_minutes: int = 15

    # CORS & Database
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:8000,http://127.0.0.1:8000"
    )
    database_url: str = ""
    rate_limit_enabled: bool = True
    trust_cloudflare_headers: bool = False
    enable_legacy_patrika_api: bool | None = None

    # Billing (Stripe + optional PayPal fallback)
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_id_founding_annual: str = ""
    stripe_price_id_manglik_pdf: str = ""
    paypal_fallback_enabled: bool = False
    paypal_founding_url: str = ""
    paypal_manglik_url: str = ""

    # Email (Resend)
    resend_api_key: str = ""
    resend_from_email: str = ""

    # Optional read-only analytics summary bearer key (404 when unset / <16 chars)
    analytics_admin_key: str = ""

    @model_validator(mode="after")
    def _normalize_and_validate(self) -> "Settings":
        self.environment = (self.environment or "development").strip().lower()
        self.ephemeris_backend = (self.ephemeris_backend or "nasa").strip().lower()

        if self.environment == "production" and self.ephemeris_backend != "nasa":
            raise ValueError(
                "EPHEMERIS_BACKEND must be 'nasa' in production (AGPLv3 Swiss Ephemeris is disallowed)."
            )

        if self.environment == "production":
            sec = (self.session_secret or "").strip()
            if sec.startswith("dev-only-") or len(sec) < 32:
                raise ValueError(
                    "SESSION_SECRET must be set to a random 32+ character secret in production."
                )

        if self.enable_legacy_patrika_api is None:
            self.enable_legacy_patrika_api = self.environment != "production"

        if "LLM_PROVIDER" not in os.environ and os.getenv("DEFAULT_LLM_PROVIDER"):
            fallback_provider = os.getenv("DEFAULT_LLM_PROVIDER", "").strip().lower()
            if fallback_provider in ("openai", "gemini"):
                self.llm_provider = fallback_provider
        self.llm_provider = (self.llm_provider or "openai").strip().lower()
        if self.llm_provider not in ("openai", "gemini"):
            self.llm_provider = "openai"

        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cors_origins_list(self) -> list[str]:
        origins: list[str] = []
        for item in (self.cors_origins or "").split(","):
            clean = item.strip().rstrip("/")
            if clean and clean != "*":
                origins.append(clean)
        return origins

    @property
    def effective_from_email(self) -> str:
        custom = (self.resend_from_email or "").strip()
        if custom:
            return custom
        return f"{self.brand_name} <brief@{self.domain}>"

    @property
    def normalized_database_url(self) -> str:
        raw = (self.database_url or "").strip()
        if not raw:
            _DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{_DEFAULT_DATA_DIR / 'app.db'}"
        if raw.startswith("postgres://"):
            return "postgresql+psycopg://" + raw[len("postgres://") :]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg://" + raw[len("postgresql://") :]
        return raw


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()


def reset_settings_cache() -> None:
    """Clear settings cache (useful when env vars change in tests)."""
    get_settings.cache_clear()
