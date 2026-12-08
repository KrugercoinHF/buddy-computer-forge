import pytest

from worker import agent


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_ollama_endpoint_must_be_loopback(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    assert agent.ollama_base_url() == "http://127.0.0.1:11434"
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://models.example.com")
    with pytest.raises(ValueError, match="loopback"):
        agent.ollama_base_url()


def test_ollama_model_discovery_uses_local_tags_api(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434")
    calls = []
    monkeypatch.setattr(agent.requests, "get", lambda url, timeout: calls.append((url, timeout)) or
                        FakeResponse({"models": [{"name": "qwen2.5:7b"}]}))
    assert agent.ollama_models() == [{"name": "qwen2.5:7b"}]
    assert calls == [("http://localhost:11434/api/tags", 5)]


def test_ollama_chat_runs_only_installed_model(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setenv("OLLAMA_MODEL_ALLOWLIST", "qwen2.5:7b")
    monkeypatch.setattr(agent, "ollama_models", lambda: [{"name": "qwen2.5:7b"}])
    calls = []

    def fake_post(url, json, timeout):
        calls.append((url, json, timeout))
        return FakeResponse({"message": {"content": "Verified local model response"}})

    monkeypatch.setattr(agent.requests, "post", fake_post)
    output = agent.run_ollama_task("ollama_chat", {
        "model": "qwen2.5:7b",
        "system": "You are a local specialist.",
        "prompt": "Summarise the task.",
        "max_tokens": 256,
    })
    assert output == "Verified local model response"
    assert calls[0][0] == "http://127.0.0.1:11434/api/chat"
    assert calls[0][1]["model"] == "qwen2.5:7b"
    assert calls[0][1]["stream"] is False
    assert calls[0][2] == (5, 180)


def test_ollama_chat_rejects_uninstalled_or_non_allowlisted_model(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setenv("OLLAMA_MODEL_ALLOWLIST", "llama3.1")
    monkeypatch.setattr(agent, "ollama_models", lambda: [{"name": "qwen2.5:7b"}])
    with pytest.raises(ValueError, match="not installed"):
        agent.run_ollama_task("ollama_chat", {"model": "missing", "prompt": "hello"})
    with pytest.raises(ValueError, match="ALLOWLIST"):
        agent.run_ollama_task("ollama_chat", {"model": "qwen2.5:7b", "prompt": "hello"})


def test_ollama_chat_enforces_prompt_and_token_limits(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(agent, "ollama_models", lambda: [{"name": "qwen2.5:7b"}])
    with pytest.raises(ValueError, match="prompt"):
        agent.run_ollama_task("ollama_chat", {"model": "qwen2.5:7b", "prompt": " "})
    with pytest.raises(ValueError, match="max_tokens"):
        agent.run_ollama_task("ollama_chat", {
            "model": "qwen2.5:7b", "prompt": "hello", "max_tokens": 100000
        })
