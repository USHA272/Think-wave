"""Application configuration and immutable GHOST PAPER domain constraints."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment configuration for the GHOST PAPER backend."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "GHOST PAPER API"
    API_V1_PREFIX: str = "/api/v1"
    DEBUG: bool = False
    ENABLE_DEV_DEMO_HELPERS: bool = True

    # Database & Supabase
    DATABASE_URL: str = "sqlite:///./ghost_paper_dev.db"
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_DB_URL: str = ""
    SUPABASE_STORAGE_BUCKET: str = "ghost-paper-bundles"
    SUPABASE_USE_STORAGE: bool = False

    @property
    def effective_database_url(self) -> str:
        """Prefer SUPABASE_DB_URL when configured, normalizing scheme and SSL for zero-error Postgres."""
        raw = (self.SUPABASE_DB_URL or self.DATABASE_URL).strip()
        if raw.startswith("postgres://"):
            raw = "postgresql+psycopg2://" + raw[len("postgres://") :]
        elif raw.startswith("postgresql://"):
            raw = "postgresql+psycopg2://" + raw[len("postgresql://") :]
        if raw.startswith("postgresql+psycopg2://") and "supabase" in raw and "sslmode=" not in raw:
            sep = "&" if "?" in raw else "?"
            raw = f"{raw}{sep}sslmode=require"
        return raw

    # Auth
    JWT_SECRET_KEY: str = "dev-insecure-jwt-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    # Cryptography keys (hex-encoded 32-byte keys for dev; override via KMS/env in prod)
    MASTER_KEK_HEX: str = "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f"
    AUTHORITY_ED25519_SEED_HEX: str = "1f1e1d1c1b1a191817161514131211100f0e0d0c0b0a09080706050403020100"
    WATERMARK_MASTER_KEY_HEX: str = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"

    # AI Pipeline
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    SENTENCE_TRANSFORMER_MODEL: str = "all-MiniLM-L6-v2"
    DUPLICATE_SIMILARITY_THRESHOLD: float = 0.85

    # WhatsApp Cloud API
    WHATSAPP_MOCK_MODE: bool = True
    WHATSAPP_API_URL: str = "https://graph.facebook.com/v21.0"
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_WEBHOOK_VERIFY_TOKEN: str = "ghost-paper-verify-token"
    WHATSAPP_APP_SECRET: str = ""

    # Blockchain (Hardhat / EVM)
    BLOCKCHAIN_MOCK_MODE: bool = True
    EVM_RPC_URL: str = "http://127.0.0.1:8545"
    GOVERNANCE_CONTRACT_ADDRESS: str = ""
    AUDIT_LEDGER_CONTRACT_ADDRESS: str = ""
    RELAYER_PRIVATE_KEY: str = ""

    # Immutable Ecosystem Constraints
    TOTAL_CENTRES: int = 500
    OFFLINE_CENTRE_RATIO: float = 0.20
    TOTAL_QUESTIONS: int = 3000
    NUM_TOPICS: int = 10
    NUM_SETTERS: int = 40
    QUESTIONS_PER_SETTER: int = 75
    QUESTIONS_PER_PAPER: int = 90
    QUESTIONS_PER_TOPIC: int = 9
    MAX_QUESTIONS_PER_SETTER_PER_PAPER: int = 6
    NUM_TRUSTEES: int = 5
    REQUIRED_TRUSTEE_APPROVALS: int = 3
    MAX_OFFLINE_PAYLOAD_BYTES: int = 200


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
