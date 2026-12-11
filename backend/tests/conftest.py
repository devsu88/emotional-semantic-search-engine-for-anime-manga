"""Test-wide guards: no outbound network, no real model requests, no settings from backend/.env."""

import ipaddress
import socket
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pydantic_ai.models
import pytest

from animevibe.config import Settings

pydantic_ai.models.ALLOW_MODEL_REQUESTS = False

_LOCAL_HOSTS = {"localhost", "testserver"}


def _is_local(host: object) -> bool:
    if not isinstance(host, str):
        return False
    if host in _LOCAL_HOSTS:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True, scope="session")
def _no_network() -> Iterator[None]:
    """Fail any test that tries to reach a host other than this machine."""
    real_connect = socket.socket.connect
    real_getaddrinfo = socket.getaddrinfo

    def guarded_connect(sock: socket.socket, address: Any) -> None:
        if sock.family != socket.AF_UNIX and not (isinstance(address, tuple) and _is_local(address[0])):
            msg = f"network access in tests: {address!r}"
            raise RuntimeError(msg)
        real_connect(sock, address)

    def guarded_getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if host is not None and not _is_local(host):
            msg = f"DNS lookup in tests: {host!r}"
            raise RuntimeError(msg)
        return real_getaddrinfo(host, *args, **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(socket.socket, "connect", guarded_connect)
        mp.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
        yield


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings in tests come only from the arguments a test passes."""
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("ANIMEVIBE_OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("ANIMEVIBE_OFFLINE", raising=False)


FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    """The invented catalog in the Kaggle files' format."""
    return FIXTURES_DIR


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Offline settings with an empty data directory and no frontend build."""
    return Settings(
        _env_file=None,
        offline=True,
        data_dir=tmp_path / "data",
        static_dir=tmp_path / "no-dist",
    )


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """Async tests (marked anyio) run on asyncio, like the app."""
    return "asyncio"
