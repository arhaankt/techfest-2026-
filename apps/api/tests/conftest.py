"""Pytest safety guard ensuring real Telegram API messages are never sent during tests."""

from __future__ import annotations

import pytest
import httpx


@pytest.fixture(autouse=True)
def _block_real_telegram_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent accidental network calls to api.telegram.org if real creds exist in .env."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "")

    original_post = httpx.Client.post
    original_get = httpx.Client.get

    def guarded_post(self, url, *args, **kwargs):  # type: ignore[no-untyped-def]
        if "api.telegram.org" in str(url):
            raise RuntimeError(
                "Blocked real Telegram POST during pytest. Mock httpx.Client in alert tests."
            )
        return original_post(self, url, *args, **kwargs)

    def guarded_get(self, url, *args, **kwargs):  # type: ignore[no-untyped-def]
        if "api.telegram.org" in str(url):
            raise RuntimeError(
                "Blocked real Telegram GET during pytest. Mock httpx.Client in alert tests."
            )
        return original_get(self, url, *args, **kwargs)

    monkeypatch.setattr(httpx.Client, "post", guarded_post)
    monkeypatch.setattr(httpx.Client, "get", guarded_get)
