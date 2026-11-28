"""API tests. The RAG call is replaced with a fake, so no Gemini calls are made."""
from fastapi.testclient import TestClient

import api

client = TestClient(api.app)


def fake_answer(question):
    hits = [{"source": "kpi_attrition.md", "score": 0.81, "text": "..."},
            {"source": "kpi_nps.md", "score": 0.62, "text": "..."}]
    return "Dormant accounts are not counted as attrition. [kpi_attrition.md]", hits, {}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_home_page_loads():
    r = client.get("/")
    assert r.status_code == 200
    assert "CX Metric Copilot" in r.text


def test_ask_returns_answer_and_sources(monkeypatch):
    monkeypatch.setattr(api, "answer_question", fake_answer)
    r = client.post("/ask", json={"question": "Are dormant accounts counted as attrition?"})
    assert r.status_code == 200
    body = r.json()
    assert body["sources"][0]["file"] == "kpi_attrition.md"
    assert "[kpi_attrition.md]" in body["answer"]


def test_rejects_too_short_question():
    r = client.post("/ask", json={"question": "hi"})
    assert r.status_code == 422


def test_model_failure_returns_502(monkeypatch):
    def broken(question):
        raise RuntimeError("quota exceeded")
    monkeypatch.setattr(api, "answer_question", broken)
    r = client.post("/ask", json={"question": "Are dormant accounts counted as attrition?"})
    assert r.status_code == 502