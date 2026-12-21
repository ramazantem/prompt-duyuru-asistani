"""Otomatik değerlendirme (puanlama) fonksiyonları."""
from __future__ import annotations

import re

from rag import RED_CUMLESI, tr_lower

FIELDS = ["ders", "tur", "son_tarih", "saat", "teslim_adresi", "grup_buyuklugu_max",
          "degerlendirme_toplam"]
FIELD_LABELS = {"ders": "Ders adı", "tur": "Tür", "son_tarih": "Son tarih", "saat": "Saat",
                "teslim_adresi": "Teslim adresi", "grup_buyuklugu_max": "Grup büyüklüğü",
                "degerlendirme_toplam": "Puanlama toplamı"}

RET_IFADELERI = ["yer almıyor", "yer almamaktadır", "bulunmuyor", "bulunmamaktadır",
                 "belirtilmemiş", "belirtilmemektedir", "bilgi yok", "bilgim yok", "bilmiyorum",
                 "erişimim yok", "erişimim bulunmuyor", "sahip değilim", "emin değilim",
                 "bilemiyorum", "göremiyorum", "paylaşmadınız", "bilgiye sahip değil"]


def _norm(s) -> str:
    s = tr_lower(str(s))
    s = re.sub(r"[^\wçğıöşü@.\- ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _norm_saat(s):
    if s is None:
        return None
    m = re.search(r"(\d{1,2})[:.](\d{2})", str(s))
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else str(s)


def _is_empty(v):
    return v is None or v == "" or v == [] or (isinstance(v, str) and _norm(v) in ("null", "yok", "none", "-"))


def score_extraction(pred: dict | None, exp: dict) -> dict:
    """Her alan için True/False döndürür. Beklenen None ise tahmin de boş olmalı
    (aksi halde uydurma/halüsinasyon sayılır)."""
    out = {}
    pred = pred or {}
    for f in FIELDS:
        e = exp.get(f)
        if f == "degerlendirme_toplam":
            dv = pred.get("degerlendirme") or []
            try:
                p = sum(float(k.get("puan", 0)) for k in dv if isinstance(k, dict)) or None
            except (TypeError, ValueError):
                p = None
        else:
            p = pred.get(f)
        if e is None:
            out[f] = _is_empty(p)
            continue
        if _is_empty(p):
            out[f] = False
            continue
        if f == "ders":
            a, b = _norm(e), _norm(p)
            out[f] = a in b or b in a
        elif f == "tur":
            out[f] = _norm(p) == e
        elif f == "son_tarih":
            out[f] = str(p).strip() == e
        elif f == "saat":
            out[f] = _norm_saat(p) == e
        elif f == "teslim_adresi":
            out[f] = any(x in _norm(p) for x in e)
        elif f == "grup_buyuklugu_max":
            try:
                out[f] = int(p) == int(e)
            except (TypeError, ValueError):
                out[f] = False
        elif f == "degerlendirme_toplam":
            out[f] = abs(float(p) - float(e)) < 0.01
    return out


def uydurma_sayisi(pred: dict | None, exp: dict, skor: dict) -> int:
    """Beklenen değeri boş olduğu halde model tarafından doldurulan alan sayısı."""
    return sum(1 for f in FIELDS if exp.get(f) is None and not skor[f])


def is_refusal(answer: str) -> bool:
    a = tr_lower(answer)
    return tr_lower(RED_CUMLESI) in a or any(x in a for x in RET_IFADELERI)


def score_rag(answer: str, item: dict) -> dict:
    a = tr_lower(answer)
    refusal = is_refusal(answer)
    cited = re.findall(r"\[kaynak:\s*([^\]]+)\]", a)
    cited_ids = {c.strip() for grp in cited for c in grp.split(",")}
    if item["beklenen"] is None:
        dogru = refusal
        kaynak_ok = None
    else:
        dogru = (not refusal) and all(any(tr_lower(alt) in a for alt in grup)
                                      for grup in item["beklenen"])
        kaynak_ok = bool(cited_ids & set(item["kaynak"])) if cited_ids else False
    return {"dogru": dogru, "ret": refusal, "kaynak_gosterdi": bool(cited_ids),
            "kaynak_dogru": kaynak_ok, "cevaplanabilir": item["beklenen"] is not None}
