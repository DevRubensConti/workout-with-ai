from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, EmailStr, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Workout AI"
    ENVIRONMENT: Literal["development", "testing", "production"] = "development"
    DEBUG: bool = False

    DATABASE_URL: str

    # Segredos obrigatórios: sem default de propósito, a app não sobe sem eles.
    SECRET_KEY: str = Field(min_length=32)
    PEPPER: str = Field(min_length=16)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # Cookie de sessão
    SECURE: bool = False
    SAME_SITE: Literal["lax", "strict", "none"] = "lax"
    COOKIE_DOMAIN: str | None = None

    ALLOWED_ORIGINS: str = "http://localhost:3000"
    FRONTEND_URL: str = "http://localhost:3000"

    GEMINI_API_KEY: SecretStr | None = None
    GEMINI_PERSONAL_DATA_ENABLED: bool = False
    GEMINI_MODEL: str = Field(default="gemini-3.6-flash", pattern=r"^gemini-[a-zA-Z0-9._-]+$")
    GEMINI_EMBEDDING_MODEL: str = Field(
        default="gemini-embedding-2", pattern=r"^gemini-[a-zA-Z0-9._-]+$"
    )
    GEMINI_TIMEOUT_SECONDS: int = Field(default=90, ge=10, le=180)
    GEMINI_MAX_OUTPUT_TOKENS: int = Field(default=32768, ge=12000, le=65536)

    OLLAMA_ENABLED: bool = False
    OLLAMA_BASE_URL: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:11434")
    OLLAMA_MODEL: str = Field(default="qwen3:4b", pattern=r"^[a-zA-Z0-9._:/-]+$")
    OLLAMA_TIMEOUT_SECONDS: int = Field(default=180, ge=10, le=180)
    OLLAMA_CONTEXT_LENGTH: int = Field(default=8192, ge=4096, le=131072)
    OLLAMA_MAX_OUTPUT_TOKENS: int = Field(default=2048, ge=256, le=32768)

    @field_validator("OLLAMA_BASE_URL")
    @classmethod
    def ollama_url_without_credentials(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        if value.username or value.password or value.query or value.fragment:
            raise ValueError("OLLAMA_BASE_URL não deve conter credenciais, query ou fragmento.")
        return value

    @field_validator("OLLAMA_MODEL")
    @classmethod
    def ollama_local_model_only(cls, value: str) -> str:
        if value.lower().endswith("cloud"):
            raise ValueError("Use um modelo local no Ollama, não uma variante cloud.")
        return value

    @model_validator(mode="after")
    def ollama_output_fits_context(self):
        if self.OLLAMA_MAX_OUTPUT_TOKENS + 512 >= self.OLLAMA_CONTEXT_LENGTH:
            raise ValueError(
                "OLLAMA_CONTEXT_LENGTH deve comportar a saída e o contexto de entrada."
            )
        return self

    # E-mail (opcional)
    MAIL_SERVER: str | None = None
    MAIL_PORT: int = 587
    MAIL_USERNAME: str | None = None
    MAIL_PASSWORD: SecretStr | None = None
    MAIL_FROM: EmailStr | None = None
    MAIL_FROM_NAME: str = "Workout AI"
    MAIL_STARTTLS: bool = True
    MAIL_SSL_TLS: bool = False
    USE_CREDENTIALS: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]

    @property
    def mail_enabled(self) -> bool:
        return bool(self.MAIL_SERVER and self.MAIL_FROM)

    @property
    def cookie_domain(self) -> str | None:
        # Variável vazia no .env chega como "" e não pode virar domínio do cookie.
        return self.COOKIE_DOMAIN or None


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
