"""
Central configuration for the Automated Package Compliance System (SIH26034).

Reads from environment variables where present, with sane defaults for local
development / hackathon demo use. Never hardcode secrets in real deployments —
set SECRET_KEY via an environment variable or .env file in production.
"""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "Automated Package Compliance System"
    PROBLEM_STATEMENT_ID: str = "26034"

    # Auth
    SECRET_KEY: str = "CHANGE_ME_dev_only_secret_key_do_not_use_in_prod"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 8  # 8 hour shift for inspectors

    # Gemini vision engine
    GEMINI_API_KEY: str = ""
    VISION_MODEL: str = "gemini-1.5-flash"

    # Storage
    DATABASE_URL: str = f"sqlite:///{BASE_DIR / 'data' / 'compliance.db'}"
    UPLOAD_DIR: Path = BASE_DIR / "data" / "uploads"
    REPORTS_DIR: Path = BASE_DIR / "data" / "reports"

    # Rule engine
    RULES_CONFIG_PATH: Path = BASE_DIR / "app" / "rules" / "legal_metrology_rules.yaml"

    # OCR / image analysis (used when COMPLIANCE_ENGINE = "ocr_rules")
    MIN_READABLE_TEXT_HEIGHT_RATIO: float = 0.008  # heuristic: text height / image height
    TESSERACT_LANG: str = "eng"

    # Compliance engine: "vision" sends the label straight to a Claude vision
    # model, which reads it AND checks it against the rules YAML in one call
    # (no local OCR/regex step, no model training). "ocr_rules" uses the local
    # Tesseract + regex pipeline instead — handy as an offline/no-API-key
    # fallback for a demo with unreliable venue wifi.
    COMPLIANCE_ENGINE: str = "vision"  # "vision" | "ocr_rules"
    VISION_MAX_IMAGE_DIMENSION: int = 1568  # downscale before sending to Gemini; keeps cost/latency down

    # CORS (frontend dev server)
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Base URL encoded into a scan's public-verification QR code, as
    # "<PUBLIC_BASE_URL>/verify/<token>". Defaults to localhost, which only
    # resolves on this machine — a phone scanning the QR on a demo stage
    # needs the machine's actual LAN IP instead, e.g.
    # PUBLIC_BASE_URL=http://192.168.1.23:5173 in backend/.env (same network
    # as the phone; find the IP with `ipconfig` on Windows).
    PUBLIC_BASE_URL: str = "http://localhost:5173"


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
