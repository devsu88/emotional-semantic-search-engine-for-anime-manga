"""Settings: the models, paths and switches that may differ between machines.

Values come from the environment (prefix ANIMEVIBE_) or from backend/.env. The API key is the
one exception to the prefix: it is read from OPENROUTER_API_KEY. Fixed limits are constants in
the module that enforces them, not settings.
"""

from pathlib import Path
from typing import Literal, Self

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
SECRETS_FILE = REPO_ROOT / "backend" / ".env"
"""Read wherever the server is started from; a missing file is fine (Docker passes the environment)."""

OFFLINE_EMBEDDING_MODEL = "offline/feature-hashing"
"""The local, deterministic embedder of offline mode and tests (no network)."""
OFFLINE_CHAT_MODEL = "offline/scripted"
"""The scripted advisor of offline mode and tests (no network)."""

FREE_VARIANT = ":free"
"""OpenRouter's suffix for a model's free variant."""

DataCollection = Literal["allow", "deny"]


def is_free(model: str) -> bool:
    """A free variant: capped at 20 requests a minute and served by providers that may train on prompts."""
    return model.endswith(FREE_VARIANT)


def base_model(model: str) -> str:
    """The slug without its variant suffix (`:free`, `:nitro`, ...): what templates and sampling follow."""
    return model.partition(":")[0]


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
    chat_model: str = "openai/gpt-6-luna"
    embedding_model: str = "nvidia/nemotron-3.5-embed-1b:free"
    judge_model: str = "anthropic/claude-haiku-5.5"

    query_cache: bool = True
    """Keep the embeddings of recent queries in memory, by their exact text. The public demo turns
    it off: on a server shared by strangers, a fast answer would tell one visitor that another
    searched the same words (intent 0002)."""
    """Only used by the evals. Not of the advisor's family, so it does not grade its own kind."""
    data_collection: DataCollection | None = None
    """OpenRouter's provider data policy (spec NFR-4, C-13). Unset: "deny" for paid models and
    "allow" for free ones, whose only provider keeps prompts and may train on them, so "deny"
    would leave them no provider at all. "deny" with a free model is refused at startup."""

    log_level: str = "INFO"

    @model_validator(mode="after")
    def _key_required_online(self) -> Self:
        key = self.openrouter_api_key.get_secret_value().strip() if self.openrouter_api_key else ""
        if not self.offline and not key:
            msg = "OPENROUTER_API_KEY is not set: put it in backend/.env, or run with ANIMEVIBE_OFFLINE=1"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _free_models_need_data_collection(self) -> Self:
        free = [model for model in (self.chat_model, self.embedding_model) if is_free(model)]
        if not self.offline and self.data_collection == "deny" and free:
            msg = (
                f"{', '.join(free)}: free models run only on providers that may train on prompts, so"
                ' ANIMEVIBE_DATA_COLLECTION="deny" leaves them none. Choose paid models or unset it.'
            )
            raise ValueError(msg)
        return self

    def data_collection_for(self, model: str) -> DataCollection:
        """The `provider.data_collection` preference sent with every request to `model`."""
        if self.data_collection is not None:
            return self.data_collection
        return "allow" if is_free(model) else "deny"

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
