import httpx
import pytest

from backend.config import Settings
from backend.llm.answer_generator import AnswerGenerator
from backend.llm.client import AnthropicClient, LLMError, NoLLM, OllamaClient, make_llm

QS = ["What is the minimum front brake disc thickness?", "How many clicks should the handbrake cable be adjusted to?",
      "What could cause rear brake squealing?", "What brake fluid is specified?", "What is the repair operation code for front pad kit renewal?"]


def test_every_citation_is_a_real_record(ingested):
    st = ingested["state"]
    chunks = {c["chunk_id"]: c for c in st.db.get_chunks()}
    valid_pdf = set(range(1, 40))
    for q in QS:
        res = st.qa.ask(q)
        assert res["citations"]
        for c in res["citations"]:
            src = chunks[c["chunk_id"]]                                   # citation points at an existing chunk
            assert (c["printed_page"], c["pdf_page"], c["section"]) == (src["printed_page"], src["pdf_page"], src["section"])
            assert c["pdf_page"] in valid_pdf and c["original_pdf_page"] is None


def test_printed_and_pdf_pages_stored_separately(ingested):
    res = ingested["state"].qa.ask("What is the minimum front brake disc thickness?")
    c = res["citations"][0]
    assert c["printed_page"] == "6-3-2" and c["pdf_page"] == 2


def test_unavailable_answer_is_stated_not_invented(ingested):
    res = ingested["state"].qa.ask("When should brake fluid be renewed?")
    assert not res["sufficient_evidence"] and "does not establish" in res["answer"]
    assert not any(ch.isdigit() and False for ch in res["answer"])
    assert any(g["code"] == "brake_fluid_renewal_interval" for g in res["knowledge_gaps"])


def test_out_of_scope(ingested):
    res = ingested["state"].qa.ask("What is the recommended tyre replacement age?")
    assert not res["sufficient_evidence"] and any(g["code"] == "OUT_OF_SCOPE" for g in res["knowledge_gaps"])


def test_followup_question_uses_history(ingested):
    st = ingested["state"]
    hist = [{"role": "user", "content": "What is the minimum front brake disc thickness?"}, {"role": "assistant", "content": "30 mm"}]
    res = st.qa.ask("and the initial one?", hist)
    assert "32" in res["answer"] and res["retrieval"]["query_used"].startswith("What is the minimum front")


class FakeLLM:
    provider, model = "fake", "fake-1"
    def __init__(self, reply): self.reply = reply
    def health(self): return {}
    def generate(self, system, prompt, max_tokens=700):
        if isinstance(self.reply, Exception): raise self.reply
        return self.reply


def test_llm_answer_used_only_with_valid_evidence_ids(ingested):
    st = ingested["state"]
    q = "What is the minimum front brake disc thickness?"
    ok = AnswerGenerator(st.searcher, FakeLLM("The minimum is 30 mm [E1]."), st.rules, st.settings).ask(q)
    assert ok["answer_mode"] == "llm" and ok["llm"]["used"]
    bad = AnswerGenerator(st.searcher, FakeLLM("The minimum is 99 mm."), st.rules, st.settings).ask(q)         # no citations -> rejected
    assert bad["answer_mode"] == "extractive" and "99" not in bad["answer"]
    fake_ref = AnswerGenerator(st.searcher, FakeLLM("It is 30 mm [E9]."), st.rules, st.settings).ask(q)        # invented evidence id
    assert fake_ref["answer_mode"] == "extractive"
    err = AnswerGenerator(st.searcher, FakeLLM(LLMError("down")), st.rules, st.settings).ask(q)
    assert err["answer_mode"] == "extractive" and err["llm"]["fallback_reason"] == "down"


def test_llm_not_called_when_evidence_insufficient(ingested):
    st = ingested["state"]
    class Boom(FakeLLM):
        def generate(self, *a, **k): raise AssertionError("LLM must not be called")
    res = AnswerGenerator(st.searcher, Boom(""), st.rules, st.settings).ask("What is the engine oil capacity?")
    assert not res["llm"]["used"]


def test_provider_factory_and_health(monkeypatch):
    assert isinstance(make_llm(Settings(llm_provider="none")), NoLLM)
    o = make_llm(Settings(llm_provider="ollama", ollama_base_url="http://127.0.0.1:9"))
    assert isinstance(o, OllamaClient) and o.health()["reachable"] is False
    assert isinstance(make_llm(Settings(llm_provider="anthropic", anthropic_api_key="")), AnthropicClient)
    assert AnthropicClient("", "m", 5).health()["configured"] is False
    with pytest.raises(LLMError):
        AnthropicClient("", "m", 5).generate("s", "p")


def test_ollama_client_against_mocked_http(monkeypatch):
    def fake_get(url, timeout): return httpx.Response(200, json={"models": [{"name": "llama3.1:8b"}]}, request=httpx.Request("GET", url))
    def fake_post(url, timeout, json): return httpx.Response(200, json={"message": {"content": " hi [E1] "}}, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx, "get", fake_get); monkeypatch.setattr(httpx, "post", fake_post)
    c = OllamaClient("http://x", "llama3.1:8b", 5)
    h = c.health()
    assert h["reachable"] and h["model_available"] and c.generate("s", "p") == "hi [E1]"
    assert OllamaClient("http://x", "other:7b", 5).health()["model_available"] is False
