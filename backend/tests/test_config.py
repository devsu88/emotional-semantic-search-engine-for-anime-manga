"""Settings: the provider data policy that follows the models (spec NFR-4, C-13)."""

import pytest
from pydantic import ValidationError

from animevibe.config import DataCollection, Settings, base_model, is_free

KEY = "test-key-config"
FREE_CHAT = "nvidia/nemotron-3-ultra-550b-a55b:free"
FREE_EMBEDDING = "nvidia/nemotron-3.5-embed-1b:free"
PAID_CHAT = "nvidia/nemotron-3-ultra-550b-a55b"
PAID_EMBEDDING = "google/gemini-embedding-2"


def online(chat: str, embedding: str, policy: DataCollection | None = None) -> Settings:
    return Settings(
        _env_file=None,
        openrouter_api_key=KEY,
        chat_model=chat,
        embedding_model=embedding,
        data_collection=policy,
    )


def test_variants() -> None:
    assert is_free(FREE_EMBEDDING)
    assert not is_free(PAID_CHAT)
    assert base_model(FREE_EMBEDDING) == "nvidia/nemotron-3.5-embed-1b"
    assert base_model(PAID_EMBEDDING) == PAID_EMBEDDING


def test_the_defaults_are_gpt_6_luna_and_the_free_nvidia_embedder() -> None:
    settings = Settings(_env_file=None, openrouter_api_key=KEY)
    assert (settings.chat_model, settings.embedding_model) == ("openai/gpt-6-luna", FREE_EMBEDDING)
    assert settings.judge_model == "anthropic/claude-haiku-5.5"
    assert settings.data_collection is None
    assert settings.data_collection_for(settings.chat_model) == "deny"
    assert settings.data_collection_for(settings.embedding_model) == "allow"


def test_free_models_allow_data_collection_and_paid_ones_deny_it() -> None:
    settings = online(FREE_CHAT, FREE_EMBEDDING)
    assert settings.data_collection_for(FREE_CHAT) == "allow"
    assert settings.data_collection_for(FREE_EMBEDDING) == "allow"
    assert settings.data_collection_for(settings.judge_model) == "deny"
    paid = online(PAID_CHAT, PAID_EMBEDDING)
    assert paid.data_collection_for(PAID_CHAT) == paid.data_collection_for(PAID_EMBEDDING) == "deny"


def test_an_explicit_policy_wins() -> None:
    assert online(PAID_CHAT, PAID_EMBEDDING, "allow").data_collection_for(PAID_CHAT) == "allow"
    assert online(PAID_CHAT, PAID_EMBEDDING, "deny").data_collection_for(PAID_CHAT) == "deny"


@pytest.mark.parametrize(("chat", "embedding"), [(FREE_CHAT, PAID_EMBEDDING), (PAID_CHAT, FREE_EMBEDDING)])
def test_deny_with_a_free_model_stops_at_startup(chat: str, embedding: str) -> None:
    with pytest.raises(ValidationError, match="free models run only on providers that may train"):
        online(chat, embedding, "deny")


def test_offline_mode_sends_nothing_so_any_policy_goes() -> None:
    assert Settings(_env_file=None, offline=True, data_collection="deny").offline
