import sys
import types

import numpy as np

from backend.retrieval.embeddings import SentenceTransformerEmbedder, TfidfEmbedder
from backend.retrieval.hybrid_search import analyze_query, rrf_fuse
from backend.retrieval.keyword_search import expand, to_match_query
from backend.retrieval.vector_store import VectorStore


def test_rrf_math():
    s = rrf_fuse([["a", "b", "c"], ["b", "a", "d"]], k=60)
    assert abs(s["a"] - (1 / 61 + 1 / 62)) < 1e-12 and abs(s["b"] - (1 / 62 + 1 / 61)) < 1e-12
    assert s["d"] < s["c"] + 1e-9 or s["d"] == 1 / 63
    assert max(s, key=s.get) in ("a", "b")
    assert rrf_fuse([["x"]], 60)["x"] == 1 / 61


def test_keyword_expansion_and_query():
    assert "squeal" in expand("squeaking noise") and "lamp" in expand("warning light")
    assert to_match_query("minimum thickness").count("OR") >= 1


def test_query_analysis_distinguishes_front_rear_handbrake_pad_disc():
    assert analyze_query("front brake disc minimum thickness")["subsystem"] == "Front Disc Brake"
    assert analyze_query("rear brake pad lining")["subsystem"] == "Rear Disc Brakes"
    assert analyze_query("handbrake adjustment")["subsystem"] == "Hand Brake"
    assert analyze_query("brake pad wear")["component"] == "pad" and analyze_query("brake disc wear")["component"] == "disc"
    assert analyze_query("which brake fluid")["component"] == "fluid"


def test_vector_store_roundtrip(tmp_path):
    e = TfidfEmbedder().fit(["front brake disc", "rear brake pad", "handbrake cable", "brake fluid dot 4"])
    vecs = e.encode_docs(["front brake disc", "rear brake pad", "handbrake cable", "brake fluid dot 4"])
    st = VectorStore(["a", "b", "c", "d"], vecs); st.save(tmp_path)
    st2 = VectorStore.load(tmp_path)
    assert st2.search(e.encode_query("rear pad"), 2)[0][0] == "b" and st2.engine in ("faiss", "numpy")


def test_sentence_transformer_adapter_with_stub(monkeypatch):
    class FakeST:
        def __init__(self, name): self.name = name
        def encode(self, texts, **kw): return np.array([[len(t) % 7 + 1, 1.0, 0.5] for t in texts], dtype="float32")
    mod = types.ModuleType("sentence_transformers"); mod.SentenceTransformer = FakeST
    monkeypatch.setitem(sys.modules, "sentence_transformers", mod)
    e = SentenceTransformerEmbedder("BAAI/bge-small-en-v1.5")
    v = e.encode_docs(["a", "bb"]); q = e.encode_query("hello")
    assert v.shape == (2, 3) and np.allclose(np.linalg.norm(v, axis=1), 1) and q.shape == (1, 3)


def test_fts5_and_hybrid_top_hits(ingested):
    s = ingested["state"].searcher
    top = s.search("What is the minimum front brake disc thickness?", k=3)
    assert top[0]["chunk"]["printed_page"] == "6-3-2" and "30 mm" in top[0]["chunk"]["text"]
    assert top[0]["vector_rank"] is not None and top[0]["keyword_rank"] is not None      # both retrievers contributed
    assert s.kw.search("handbrake clicks", 5)                                               # FTS5 works on its own


def test_front_rear_and_pad_disc_distinction(ingested):
    s = ingested["state"].searcher
    rear = s.search("rear brake disc minimum thickness", k=2)[0]["chunk"]
    assert rear["subsystem"] == "Rear Disc Brakes" and "26" in rear["text"]
    pad = s.search("minimum front brake pad lining thickness", k=1)[0]["chunk"]
    assert "2.5" in pad["text"] and "lining" in pad["text"].lower()
    hb = s.search("handbrake pad minimum lining thickness", k=1)[0]["chunk"]
    assert hb["subsystem"] == "Hand Brake"


def test_metadata_filter(ingested):
    s = ingested["state"].searcher
    hits = s.search("minimum thickness", k=10, subsystem="Rear Disc Brakes")
    assert hits and all(h["chunk"]["subsystem"] == "Rear Disc Brakes" for h in hits)
    hits = s.search("minimum thickness", k=10, content_types=["specification"])
    assert hits and all(h["chunk"]["content_type"] == "specification" for h in hits)


def test_embedding_fallback_is_recorded(ingested):
    meta = ingested["state"].index_meta
    assert meta["embedding_backend"] in ("tfidf", "sentence_transformers")
    if meta["embedding_backend"] == "tfidf":
        assert meta["fallback_reason"]
