from agentbridge import config


def test_default_port_and_overridable(monkeypatch):
    monkeypatch.delenv("AGENTBRIDGE_PORT", raising=False)
    assert config.get_port() == 7777
    monkeypatch.setenv("AGENTBRIDGE_PORT", "8123")
    assert config.get_port() == 8123


def test_base_url_is_localhost(monkeypatch):
    monkeypatch.setenv("AGENTBRIDGE_PORT", "7777")
    assert config.base_url() == "http://127.0.0.1:7777"
