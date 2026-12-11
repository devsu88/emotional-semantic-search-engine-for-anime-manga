"""API tests: routes, errors and headers, through FastAPI's in-process test client."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from animevibe.api import create_app
from animevibe.config import Settings


def test_meta_answers_before_any_index(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/meta")
    assert response.status_code == 200
    assert response.json()["index"]["status"] == "missing"


def test_app_refuses_to_start_online_without_a_key() -> None:
    with pytest.raises(ValidationError, match="OPENROUTER_API_KEY is not set"):
        Settings(_env_file=None, offline=False)
