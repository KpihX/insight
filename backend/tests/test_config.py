"""Configuration and secret-boundary tests."""

from __future__ import annotations

from insight_api import config


def test_config_jsonc_comments_are_stripped():
    raw = '{ "a": 1, // comment\n /* block */ "b": "http://example.com/x" }'
    assert config._strip_jsonc(raw) == '{ "a": 1, \n  "b": "http://example.com/x" }'


def test_config_exposes_runtime_defaults():
    cfg = config.get_config()
    assert cfg["settings"]["classifier"]["base_url"].startswith("https://")
    assert cfg["settings"]["database"]["database_name"]
    assert config.param("api", "port", 8000) == 8000
    assert "classify" in config.prompt("classifier_system").lower()


def test_missing_secret_is_empty_when_not_required(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    assert config.secret("NVIDIA_API_KEY") == ""
