"""No network or model weights required for local routing regressions."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from threading import Thread

import httpx
import pytest
from conftest import auth, login

from app.ai.embeddings import build_embedding_service
from app.ai.providers import build_llm_provider
from app.config import Settings, get_settings


def local(**overrides):
    return Settings(
        ai_provider="local_transformers",
        ai_api_key="dummy-cloud-key",
        ai_base_url="https://not-a-service.invalid",
        embedding_provider="openai_compatible",
        embedding_api_key="dummy-embedding-key",
        **overrides,
    )


def test_local_provider_has_no_cloud_secret_or_remote_embedding(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("No remote requests expected")

    monkeypatch.setattr(httpx, "post", forbidden)
    settings = local(local_model_port=18201, ai_max_tokens=9000)
    client = build_llm_provider(settings)
    assert client.settings.ai_api_key is None
    assert client.settings.ai_base_url == "http://127.0.0.1:18201/v1"
    assert client.settings.ai_max_tokens == 1536
    assert build_embedding_service(settings).embed(["春日"]).model.startswith("local-hash")


def test_text_only_disallows_online_speech(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_provider", "local_transformers")
    token, _ = login(client, "13800000241", "测试成员")
    assert client.get("/api/v1/portal/capabilities").json()["local_text_only"] is True
    response = client.post("/api/v1/portal/speech", json={"text": "测试"}, headers=auth(token))
    assert response.status_code == 409


def worker_module():
    path = Path(__file__).resolve().parents[3] / "scripts" / "local_model.py"
    spec = spec_from_file_location("local_model", path)
    worker = module_from_spec(spec)
    spec.loader.exec_module(worker)
    return worker


@pytest.mark.asyncio
async def test_local_chat_uses_loopback_only(monkeypatch):
    worker = worker_module()

    def fake(messages, limit):
        assert messages == [{"role": "user", "content": "欢迎"}]
        return "您好", 7, 2

    server = worker.ThreadingHTTPServer(
        ("127.0.0.1", 0), worker.handler("test-model", "local-writer", fake)
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
        monkeypatch.setenv("NO_PROXY", "")
        provider = build_llm_provider(local(local_model_port=server.server_port))
        reply = await provider.chat([{"role": "user", "content": "欢迎"}])
        assert reply.model == "test-model"
        assert reply.text == "您好"
        assert reply.usage["total_tokens"] == 9
        async with httpx.AsyncClient(trust_env=False) as client:
            url = provider.settings.ai_base_url
            assert (await client.get(url + "/models")).json()["data"][0]["id"] == "test-model"
            denied = await client.get(url + "/models", headers={"Origin": "https://example.org"})
            assert denied.status_code == 403
            bad = await client.post(url + "/chat/completions", json={"messages": []})
            assert bad.status_code == 400
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)


def test_invalid_inputs_rejected_before_generation():
    worker = worker_module()
    for delta in [
        {"stream": True}, {"messages": [{"role": "user", "content": []}]},
        {"max_tokens": 0}, {"max_tokens": 1537}, {"model": "unknown"},
    ]:
        body = {"model": "local-writer", "messages": [{"role": "user", "content": "hi"}]}
        with pytest.raises((ValueError, TypeError)):
            worker.validate(body | delta, ("local-writer",))
