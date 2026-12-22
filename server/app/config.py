from urllib.parse import urlparse, urlunparse

from pydantic_settings import BaseSettings

DEV_SECRET = "dev-only-insecure-secret"


def _clean_url_for_asyncpg(url: str) -> str:
    url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    parsed = urlparse(url)
    query_params = parsed.query.split("&") if parsed.query else []
    cleaned_params = [
        p
        for p in query_params
        if not p.startswith("sslmode=") and not p.startswith("channel_binding=")
    ]
    if cleaned_params:
        new_query = "&".join(cleaned_params)
        parsed = parsed._replace(query=new_query)
    else:
        parsed = parsed._replace(query="")
    return urlunparse(parsed)


class Settings(BaseSettings):
    DATABASE_URL: str
    ENVIRONMENT: str = "development"

    # --- MITS Account / Zitadel ------------------------------------------------
    # The app is a public PKCE client. There is no client secret.
    ZITADEL_ISSUER: str = ""
    ZITADEL_CLIENT_ID: str = ""
    ZITADEL_PROJECT_ID: str = ""
    ZITADEL_ORG_ID: str = ""
    ZITADEL_REDIRECT_URI: str = "http://localhost:3000/api/auth/callback"
    ZITADEL_POST_LOGOUT_URI: str = "http://localhost:3000/login"
    ZITADEL_UI_LOCALE: str = "ms"

    # Roles that may open the app at all, and the roles that unlock the
    # management UI. Both are IAM/Zitadel role keys, not local labels.
    ZITADEL_REQUIRED_ROLE: str = "warden,ketua_warden,admin_sekolah,super_admin"
    ADMIN_ROLES: str = "ketua_warden,admin_sekolah,super_admin"
    WARDEN_ROLE: str = "warden"

    # --- Server-side sessions --------------------------------------------------
    APP_SECRET: str = DEV_SECRET
    APP_URL: str = "http://localhost:3000"
    WEB_ORIGIN: str = "http://localhost:3000"
    SESSION_COOKIE_NAME: str = "logtugas_session"
    WARDEN_SESSION_TTL_HOURS: int = 168
    ADMIN_SESSION_TTL_HOURS: int = 12
    COOKIE_SECURE: bool = False

    # --- MITS IAM delegated role API ------------------------------------------
    # IAM_API_URL is the full delegated base (…/api/delegated).
    # MITS_IAM_BASE_URL is the console host; /api/delegated is appended.
    IAM_API_URL: str = ""
    MITS_IAM_BASE_URL: str = ""
    IAM_TIMEOUT_SECONDS: float = 10.0

    # --- Brevo transactional email --------------------------------------------
    BREVO_API_KEY: str = ""
    EMAIL_FROM: str = "info@elysiaa.com"
    EMAIL_FROM_NAME: str = "Mits Warden"
    EMAIL_ENABLED: bool = True
    DEV_EMAIL_RECIPIENTS: str = ""
    FRONTEND_URL: str = ""

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() in {"production", "prod"}

    @property
    def async_database_url(self) -> str:
        return _clean_url_for_asyncpg(self.DATABASE_URL)

    @property
    def is_local_database(self) -> bool:
        host = (urlparse(self.DATABASE_URL).hostname or "").lower()
        return host in {"localhost", "127.0.0.1", "::1"}

    @property
    def required_role_list(self) -> list[str]:
        return [role.strip() for role in self.ZITADEL_REQUIRED_ROLE.split(",") if role.strip()]

    @property
    def admin_role_list(self) -> list[str]:
        return [role.strip() for role in self.ADMIN_ROLES.split(",") if role.strip()]

    @property
    def dev_email_recipient_list(self) -> list[str]:
        return [item.strip() for item in self.DEV_EMAIL_RECIPIENTS.split(",") if item.strip()]

    @property
    def email_base_url(self) -> str:
        return (self.FRONTEND_URL or self.APP_URL).rstrip("/")

    @property
    def delegated_api_base(self) -> str:
        if self.IAM_API_URL.strip():
            return self.IAM_API_URL.strip().rstrip("/")
        base = self.MITS_IAM_BASE_URL.strip().rstrip("/")
        return f"{base}/api/delegated" if base else ""

    def validate_runtime(self) -> None:
        """Fail fast on a misconfigured production deployment."""
        if not self.is_production:
            return
        missing = [
            name
            for name, value in (
                ("APP_SECRET", self.APP_SECRET != DEV_SECRET),
                ("APP_URL", not self.APP_URL.startswith("http://localhost")),
                ("WEB_ORIGIN", not self.WEB_ORIGIN.startswith("http://localhost")),
                ("ZITADEL_ISSUER", bool(self.ZITADEL_ISSUER)),
                ("ZITADEL_CLIENT_ID", bool(self.ZITADEL_CLIENT_ID)),
                ("ZITADEL_ORG_ID", bool(self.ZITADEL_ORG_ID)),
                ("ZITADEL_PROJECT_ID", bool(self.ZITADEL_PROJECT_ID)),
                ("ZITADEL_REDIRECT_URI", "localhost" not in self.ZITADEL_REDIRECT_URI),
                ("ZITADEL_POST_LOGOUT_URI", "localhost" not in self.ZITADEL_POST_LOGOUT_URI),
                ("MITS_IAM_BASE_URL / IAM_API_URL", bool(self.delegated_api_base)),
                ("BREVO_API_KEY", bool(self.BREVO_API_KEY) or not self.EMAIL_ENABLED),
                ("COOKIE_SECURE", self.COOKIE_SECURE),
            )
            if not value
        ]
        if missing:
            raise RuntimeError("Konfigurasi produksi tidak lengkap: " + ", ".join(missing))

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()  # pyright: ignore[reportCallIssue]
settings.validate_runtime()
