"""Settings: the models, paths and switches that may differ between machines.

Values come from the environment (prefix ANIMEVIBE_) or from backend/.env. The API key is the
one exception to the prefix: it is read from OPENROUTER_API_KEY. Fixed limits are constants in
the module that enforces them, not settings.
"""

from pathlib import Path
from typing import Self

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
SECRETS_FILE = REPO_ROOT / "backend" / ".env"
"""Read wherever the server is started from; a missing file is fine (Docker passes the environment)."""

OFFLINE_EMBEDDING_MODEL = "offline/feature-hashing"
"""The local, deterministic embedder of offline mode and tests (no network)."""
OFFLINE_CHAT_MODEL = "offline/scripted"
"""The scripted advisor of offline mode and tests (no network)."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ANIMEVIBE_", env_file=SECRETS_FILE, env_file_encoding="utf-8", extra="ignore"
    )

    openrouter_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("OPENROUTER_API_KEY", "ANIMEVIBE_OPENROUTER_API_KEY")
    )
    offline: bool = False
    """Run on the invented fixtures with a local embedder and a scripted advisor: no key, no network."""

    data_dir: Path = REPO_ROOT / "data"
    fixtures_dir: Path = REPO_ROOT / "backend" / "fixtures"
    """The invented catalog used by tests and offline mode."""
    static_dir: Path = REPO_ROOT / "frontend" / "dist"

    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    chat_model: str = "google/gemini-3.8-flash"
    embedding_model: str = "google/gemini-embedding-2"
    judge_model: str = "anthropic/claude-sonnet-5.5"
    """Only used by the evals."""

    log_level: str = "INFO"

    @model_validator(mode="after")
    def _key_required_online(self) -> Self:
        key = self.openrouter_api_key.get_secret_value().strip() if self.openrouter_api_key else ""
        if not self.offline and not key:
            msg = "OPENROUTER_API_KEY is not set: put it in backend/.env, or run with ANIMEVIBE_OFFLINE=1"
            raise ValueError(msg)
        return self

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "index"

    @property
    def active_embedding_model(self) -> str:
        return OFFLINE_EMBEDDING_MODEL if self.offline else self.embedding_model

    @property
    def active_chat_model(self) -> str:
        return OFFLINE_CHAT_MODEL if self.offline else self.chat_model

    def api_key(self) -> str:
        """The OpenRouter key, for online clients only."""
        if self.openrouter_api_key is None:
            msg = "no OpenRouter key in offline mode"
            raise RuntimeError(msg)
        return self.openrouter_api_key.get_secret_value().strip()
