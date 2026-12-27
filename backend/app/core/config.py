import os
from typing import List, Set
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_AI_MODEL = "gemini-3.5-flash-lite"
SUPPORTED_GEMINI_MODEL_PREFIXES = ("gemini-3.5-", "gemini-3.1-", "gemini-3-", "gemini-2.5-", "gemini-2.0-", "gemini-1.5-")
INVALID_AI_MODELS = {"gemini-3.8-flash"}

# Local-development-only fallback secret. NEVER permitted when ENVIRONMENT is production/staging.
_DEV_ENVIRONMENTS = {"development", "dev", "local", "test"}
_DEV_DEFAULT_SECRET_KEY = "edufusion_local_dev_only_secret_key_do_not_use_in_production_2026"
_DISALLOWED_PROD_SECRETS = {
    "",
    _DEV_DEFAULT_SECRET_KEY,
    "edufusion_super_secret_jwt_key_exam_coach_2026_xyz_auth_secret",
    "changeme",
    "secret",
    "default",
}
MIN_PRODUCTION_SECRET_LENGTH = 32


def validate_ai_model(model_name: str) -> str:
    """Validate that the configured Gemini model identifier is well-formed and supported."""
    cleaned = (model_name or "").strip()
    if not cleaned:
        raise ValueError(
            f"AI_MODEL cannot be empty. Configure a supported Google Gemini model such as '{DEFAULT_AI_MODEL}'."
        )
    if cleaned in INVALID_AI_MODELS or not cleaned.startswith(SUPPORTED_GEMINI_MODEL_PREFIXES):
        raise ValueError(
            f"Unsupported or invalid AI_MODEL '{cleaned}'. "
            f"Expected a supported Google Gemini model starting with one of {SUPPORTED_GEMINI_MODEL_PREFIXES} "
            f"(default: '{DEFAULT_AI_MODEL}')."
        )
    return cleaned


def validate_secret_key(environment: str, secret_key: str) -> str:
    """
    Enforce secure JWT signing secret configuration:
      - In production/staging (any environment outside development/dev/local/test),
        fail securely if SECRET_KEY is missing, weak (<32 chars), or matches a dev/placeholder value.
      - Never expose the secret value in error messages or logs.
      - In local development/test, allow explicit local dev fallback if SECRET_KEY is unset.
    """
    env_norm = (environment or "development").strip().lower()
    cleaned = (secret_key or "").strip()

    if env_norm in _DEV_ENVIRONMENTS:
        return cleaned if cleaned else _DEV_DEFAULT_SECRET_KEY

    if not cleaned or cleaned in _DISALLOWED_PROD_SECRETS or len(cleaned) < MIN_PRODUCTION_SECRET_LENGTH:
        raise RuntimeError(
            f"SECURITY ERROR: Invalid or missing SECRET_KEY for ENVIRONMENT='{env_norm}'. "
            f"Configure a strong, randomly generated SECRET_KEY (>= {MIN_PRODUCTION_SECRET_LENGTH} characters) "
            "in environment variables before starting the application."
        )
    return cleaned


class Settings(BaseSettings):
    PROJECT_NAME: str = "EduLearn AI"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DATABASE_URL: str = "sqlite:///./edufusion.db"
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    GEMINI_API_KEY: str = ""
    AI_MODEL: str = DEFAULT_AI_MODEL
    GEMINI_TIMEOUT_SECONDS: float = 45.0
    GEMINI_MAX_RETRIES: int = 3
    GEMINI_RETRY_BASE_DELAY_SECONDS: float = 1.0
    GEMINI_RETRY_MAX_DELAY_SECONDS: float = 16.0
    ANTHROPIC_API_KEY: str = ""
    AI_SUMMARY_MODEL: str = DEFAULT_AI_MODEL
    PROMPT_VERSION: str = "v3.0"
    MODEL_VERSION: str = DEFAULT_AI_MODEL
    THINKING_LEVEL_DETAILED: str = "HIGH"
    THINKING_LEVEL_EXAM_NOTES: str = "MEDIUM"
    THINKING_LEVEL_QUICK: str = "LOW"
    THINKING_LEVEL_ASSESSMENT: str = "MEDIUM"
    UPLOAD_DIR: str = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "uploads"))

    # Explicit CORS origins (comma-separated). Wildcard '*' is intentionally disallowed with credentials.
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"

    # Demo seeding protection: disabled in production and off by default unless explicitly enabled.
    ENABLE_DEMO_SEED: bool = False
    DEMO_SEED_SECRET: str = ""

    # Explicit OCR Reviewer authorization (Phase 2A):
    # Comma-separated allowlist of authenticated reviewer emails + optional X-OCR-Reviewer-Key header.
    OCR_REVIEWER_EMAILS: str = ""
    OCR_REVIEW_ADMIN_KEY: str = ""

    # Rate limiting toggle (enabled by default; in-memory single-process sliding window)
    RATE_LIMIT_ENABLED: bool = True

    WEIGHT_URGENCY: float = 0.40
    WEIGHT_WORKLOAD: float = 0.25
    WEIGHT_WEAKNESS: float = 0.25
    WEIGHT_REVISION: float = 0.10

    THRESHOLD_WEAK: float = 50.0
    THRESHOLD_STRONG: float = 75.0

    def model_post_init(self, __context) -> None:
        # Validate and resolve SECRET_KEY securely at startup
        self.SECRET_KEY = validate_secret_key(self.ENVIRONMENT, self.SECRET_KEY)

    @property
    def is_production(self) -> bool:
        return (self.ENVIRONMENT or "development").strip().lower() not in _DEV_ENVIRONMENTS

    @property
    def ocr_reviewer_emails_set(self) -> Set[str]:
        return {e.strip().lower() for e in (self.OCR_REVIEWER_EMAILS or "").split(",") if e.strip()}

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip().rstrip("/") for o in (self.CORS_ORIGINS or "").split(",") if o.strip()]
        # Never allow wildcard '*' alongside allow_credentials=True
        return [o for o in origins if o != "*"]

    def is_valid_ai_model(self) -> bool:
        try:
            validate_ai_model(self.AI_MODEL)
            return True
        except ValueError:
            return False

    model_config = SettingsConfigDict(
        case_sensitive=True,
        extra="ignore",
        env_file=[".env", "../.env"],
        env_file_encoding="utf-8"
    )


settings = Settings()
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
