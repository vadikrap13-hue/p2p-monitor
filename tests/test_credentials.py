"""Guards against a credential living in the source tree.

`config.py` used to carry a real Telegram bot token as the default value of
`os.environ.get("P2P_BOT_TOKEN", ...)`. Nothing was configured on the host, so
the default was what actually ran - and it belonged to a *different* service on
the same machine. Two processes then polled getUpdates for one bot, each taking
half the other's updates, for as long as the journal goes back.

A hard-coded fallback secret fails in the worst way available: it works. These
tests fail if one is added again.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# <bot id>:<secret> - the shape Telegram issues.
TOKEN_SHAPE = re.compile(r"\b\d{8,11}:[A-Za-z0-9_-]{30,}\b")

SKIP_DIRS = {".git", "venv", ".venv", "__pycache__", "data", "node_modules"}


def source_files():
    for p in ROOT.rglob("*"):
        if p.is_file() and not SKIP_DIRS & set(p.parts):
            if p.suffix in {".py", ".yml", ".yaml", ".json", ".html", ".js",
                            ".md", ".txt", ".cfg", ".ini", ".conf", ".env"}:
                yield p


def test_no_telegram_token_literal_anywhere_in_the_tree():
    offenders = []
    for p in source_files():
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if TOKEN_SHAPE.search(text):
            offenders.append(str(p.relative_to(ROOT)))
    assert not offenders, (
        f"a Telegram-token-shaped literal is committed in: {offenders}. "
        "Credentials belong in the environment, never in a default value."
    )


def test_the_token_default_is_empty(monkeypatch):
    """With nothing in the environment, the token must be empty - not a fallback."""
    monkeypatch.delenv("P2P_BOT_TOKEN", raising=False)
    import importlib

    import config
    importlib.reload(config)

    assert config.TELEGRAM_TOKEN == "", (
        "config falls back to a hard-coded token; an unconfigured deployment "
        "would run on someone else's bot"
    )


def test_the_token_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("P2P_BOT_TOKEN", "123456789:test-token-value")
    import importlib

    import config
    importlib.reload(config)

    assert config.TELEGRAM_TOKEN == "123456789:test-token-value"


def test_allowed_user_ids_default_to_a_closed_list(monkeypatch):
    """An empty allowlist is open to anyone who finds the bot; make it visible."""
    monkeypatch.delenv("P2P_ALLOWED_USER_IDS", raising=False)
    import importlib

    import config
    importlib.reload(config)

    assert config.ALLOWED_USER_IDS == []


@pytest.fixture(autouse=True)
def _restore_config():
    """Leave `config` as the rest of the suite expects it."""
    yield
    import importlib

    import config
    importlib.reload(config)
