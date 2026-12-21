"""Görev 1 – Duyurudan bilgi çıkarımı (Structured Output).

Üç prompt sürümü karşılaştırılır:
  v1  Zero-shot      : Sistem promptu yok, alan adları dışında hiçbir kural yok.
  v2  Role + Schema  : Rol tanımlı sistem promptu, ayrıntılı JSON şeması,
                       alan kuralları, duyuru tarihi bağlamı, JSON modu.
  v3  v2 + Few-shot  : 3 çözümlü örnek (soru/cevap çiftleri olarak) +
                       şema doğrulaması başarısız olursa hatayı modele geri
                       gönderen tek turluk öz-düzeltme (self-correction).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from pydantic import ValidationError

from llm import parse_json
from prompts import fewshot_examples, render
from schemas import DuyuruBilgisi

VERSIONS = {
    "v1": "Zero-shot (temel)",
    "v2": "Role + Structured Output",
    "v3": "Role + Structured Output + Few-shot + Self-correction",
}


@dataclass
class ExtractionResult:
    data: dict | None
    raw: str
    json_ok: bool
    schema_ok: bool
    errors: list[str] = field(default_factory=list)
    llm_calls: int = 0
    latency: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    messages: list[dict] = field(default_factory=list)


def build_messages(version: str, duyuru: str, duyuru_tarihi: str | None) -> list[dict]:
    tarih = duyuru_tarihi or "bilinmiyor"
    if version == "v1":
        return [{"role": "user", "content": render("extraction_v1_user.md", duyuru=duyuru)}]

    messages = [{"role": "system", "content": render("extraction_system.md")}]
    if version == "v3":
        # Few-shot: örnekler gerçek bir konuşma geçmişi gibi verilir
        for ex in fewshot_examples():
            messages.append({"role": "user", "content": render(
                "extraction_user.md", duyuru=ex["duyuru"], duyuru_tarihi=ex["duyuru_tarihi"])})
            messages.append({"role": "assistant",
                             "content": json.dumps(ex["cikti"], ensure_ascii=False)})
    messages.append({"role": "user", "content": render(
        "extraction_user.md", duyuru=duyuru, duyuru_tarihi=tarih)})
    return messages


def _validate(raw: str):
    """(data, json_ok, schema_ok, errors) döndürür."""
    try:
        data = parse_json(raw)
    except ValueError:
        return None, False, False, ["Çıktı geçerli bir JSON değil."]
    if not isinstance(data, dict):
        return None, True, False, ["Çıktı bir JSON nesnesi olmalı."]
    try:
        model = DuyuruBilgisi.model_validate(data)
        return model.model_dump(), True, True, []
    except ValidationError as e:
        errs = [f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors()]
        return data, True, False, errs


def extract(llm, duyuru: str, version: str = "v3",
            duyuru_tarihi: str | None = None) -> ExtractionResult:
    messages = build_messages(version, duyuru, duyuru_tarihi)
    json_mode = version != "v1"
    r = llm.chat(messages, json_mode=json_mode, temperature=0)
    data, json_ok, schema_ok, errors = _validate(r.text)
    res = ExtractionResult(data, r.text, json_ok, schema_ok, errors, 1, r.latency,
                           r.input_tokens, r.output_tokens, messages)

    # v3: öz-düzeltme döngüsü (en fazla 1 tur)
    if version == "v3" and not schema_ok:
        fix_messages = messages + [
            {"role": "assistant", "content": r.text},
            {"role": "user", "content": render("extraction_fix.md",
                                               hatalar="\n".join(f"- {e}" for e in errors))},
        ]
        r2 = llm.chat(fix_messages, json_mode=True, temperature=0)
        data2, json_ok2, schema_ok2, errors2 = _validate(r2.text)
        res = ExtractionResult(data2 if data2 is not None else data, r2.text, json_ok2, schema_ok2,
                               errors2, 2, r.latency + r2.latency,
                               r.input_tokens + r2.input_tokens,
                               r.output_tokens + r2.output_tokens, fix_messages)
    return res
