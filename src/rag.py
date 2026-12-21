"""Görev 2 – Duyurular üzerinden soru-cevap (RAG: Retrieval-Augmented Generation).

Akış:  soru -> [Retriever] en ilgili k duyuru parçası -> [LLM] bağlamla cevap

Retriever: TF-IDF + karakter n-gram (3-5). Türkçe eklemeli bir dil olduğu için
("teslim", "teslimi", "teslimine") kelime yerine karakter parçaları üzerinden
benzerlik hesaplamak daha sağlamdır. Ek API çağrısı gerektirmez, deterministiktir.

Prompt sürümleri:
  v1  Bağlamsız zero-shot : Model yalnızca kendi bilgisiyle cevaplar (RAG yok).
  v2  Temel RAG           : Bulunan parçalar + "bu duyurulara göre cevapla".
  v3  Optimize RAG        : Rol + katı dayanak (grounding) kuralları + sabit
                            ret cümlesi + kaynak gösterme + few-shot örnekler.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from prompts import render

VERSIONS = {
    "v1": "Bağlamsız zero-shot (RAG yok)",
    "v2": "Temel RAG",
    "v3": "Optimize RAG (Role + Grounding + Few-shot + Kaynak)",
}
RED_CUMLESI = "Bu bilgi duyurularda yer almıyor."


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


@dataclass
class Chunk:
    doc_id: str
    baslik: str
    text: str


class Retriever:
    def __init__(self, max_chars: int = 600):
        self.max_chars = max_chars
        self.chunks: list[Chunk] = []
        self.vectorizer = None
        self.matrix = None

    @staticmethod
    def load_dir(path: str) -> list[dict]:
        docs = []
        for fn in sorted(os.listdir(path)):
            if fn.endswith(".txt"):
                with open(os.path.join(path, fn), encoding="utf-8") as f:
                    docs.append({"id": fn[:-4], "metin": f.read()})
        return docs

    def build(self, docs: list[dict]):
        """docs: [{"id": ..., "metin": ...}]"""
        self.chunks = []
        for d in docs:
            lines = [ln for ln in d["metin"].splitlines() if not ln.startswith("duyuru_tarihi:")]
            text = "\n".join(lines).strip()
            baslik = text.splitlines()[0].strip() if text else d["id"]
            paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
            buf = ""
            for p in paras:
                if buf and len(buf) + len(p) > self.max_chars:
                    self.chunks.append(Chunk(d["id"], baslik, buf))
                    buf = p
                else:
                    buf = f"{buf}\n{p}".strip()
            if buf:
                self.chunks.append(Chunk(d["id"], baslik, buf))
        # Her parçanın başına duyuru başlığı eklenir: "ML final" gibi sorular
        # başlıktaki ders adıyla eşleşebilsin.
        corpus = [tr_lower(f"{c.baslik}\n{c.text}") for c in self.chunks]
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5),
                                          sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform(corpus)
        return self

    def search(self, query: str, k: int = 4) -> list[tuple[Chunk, float]]:
        q = self.vectorizer.transform([tr_lower(query)])
        sims = cosine_similarity(q, self.matrix)[0]
        idx = sims.argsort()[::-1][:k]
        return [(self.chunks[i], float(sims[i])) for i in idx]


def format_context(hits) -> str:
    return "\n\n".join(f"[duyuru: {c.doc_id}] {c.baslik}\n{c.text}" for c, _ in hits)


@dataclass
class RAGResult:
    answer: str
    retrieved: list[tuple[str, float]] = field(default_factory=list)
    latency: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    messages: list[dict] = field(default_factory=list)


def build_messages(version: str, soru: str, hits, bugun: str) -> list[dict]:
    if version == "v1":
        return [{"role": "user", "content": render("rag_v1_user.md", soru=soru)}]
    baglam = format_context(hits)
    if version == "v2":
        return [{"role": "user", "content": render("rag_v2_user.md", baglam=baglam, soru=soru)}]
    return [{"role": "system", "content": render("rag_v3_system.md", bugun=bugun)},
            {"role": "user", "content": render("rag_v3_user.md", baglam=baglam, soru=soru)}]


def answer(llm, retriever: Retriever, soru: str, version: str = "v3",
           bugun: str = "2026-12-21", k: int = 4) -> RAGResult:
    hits = retriever.search(soru, k=k) if version != "v1" else []
    messages = build_messages(version, soru, hits, bugun)
    r = llm.chat(messages, temperature=0)
    return RAGResult(r.text.strip(), [(c.doc_id, round(s, 3)) for c, s in hits], r.latency,
                     r.input_tokens, r.output_tokens, messages)
