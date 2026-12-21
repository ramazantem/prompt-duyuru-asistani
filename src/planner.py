"""Görev 3 – Çalışma planı üretimi (Prompt Chaining).

İki yaklaşım karşılaştırılır:
  tek     : Tek bir prompt. Ham duyurular verilir, plan istenir.
  zincir  : Görev birbirini besleyen adımlara bölünür:
            1) Bilgi çıkarımı (extraction v3) -> teslim/sınav listesi
            2) Görev ayrıştırma (LLM)         -> somut alt görevler + süre tahmini
            3) Takvimleme (LLM)               -> günlere yerleştirme
            4) Doğrulama (Python)             -> kısıt ihlallerini tespit et
            5) Düzeltme (LLM, gerekirse)      -> ihlaller modele geri bildirilir
"""
from __future__ import annotations

import datetime as dt
import json
from collections import defaultdict
from dataclasses import dataclass, field

from pydantic import ValidationError

from extraction import extract
from llm import parse_json
from prompts import render
from rag import tr_lower
from schemas import Plan

VERSIONS = {"tek": "Tek prompt", "zincir": "Prompt Chaining (4 adım + doğrulama)"}


@dataclass
class PlanResult:
    plan: list[dict] = field(default_factory=list)
    notlar: list[str] = field(default_factory=list)
    teslimler: list[dict] = field(default_factory=list)
    gorevler: list[dict] = field(default_factory=list)
    ihlaller_ilk: list[str] = field(default_factory=list)
    ihlaller: list[str] = field(default_factory=list)
    json_ok: bool = True
    adimlar: list[dict] = field(default_factory=list)   # her LLM çağrısının özeti

    @property
    def llm_calls(self):
        return len(self.adimlar)

    @property
    def latency(self):
        return round(sum(a["latency"] for a in self.adimlar), 2)

    @property
    def tokens(self):
        return sum(a["in"] + a["out"] for a in self.adimlar)


def _ders_eslesir(a: str, b: str) -> bool:
    a, b = tr_lower(a).strip(), tr_lower(b).strip()
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    ta, tb = set(a.split()), set(b.split())
    return len(ta & tb) / max(1, min(len(ta), len(tb))) >= 0.6


def validate_plan(plan: list[dict], teslimler: list[dict], bugun: str,
                  gunluk_saat: float) -> list[str]:
    """Planı kesin kurallara göre kontrol eder, ihlal listesini döndürür."""
    ihlaller = []
    today = dt.date.fromisoformat(bugun)
    # Ders başına en geç teslim (tarih, saat)
    son = {}
    for t in teslimler:
        if not t.get("son_tarih"):
            continue
        key = t["ders"]
        cur = (t["son_tarih"], t.get("saat") or "23:59")
        if key not in son or cur > son[key]:
            son[key] = cur

    gunluk = defaultdict(float)
    for i, p in enumerate(plan):
        try:
            d = dt.date.fromisoformat(p["tarih"])
        except (ValueError, KeyError, TypeError):
            ihlaller.append(f"Satır {i + 1}: geçersiz tarih '{p.get('tarih')}'")
            continue
        gunluk[p["tarih"]] += float(p.get("saat") or 0)
        if d < today:
            ihlaller.append(f"{p['tarih']} – '{p.get('gorev', '')}' bugünden ({bugun}) önce planlanmış")
        for ders, (s_tarih, s_saat) in son.items():
            if _ders_eslesir(p.get("ders", ""), ders):
                sd = dt.date.fromisoformat(s_tarih)
                if d > sd:
                    ihlaller.append(f"{p['tarih']} – {ders}: görev son tarihten ({s_tarih}) sonra")
                elif d == sd and s_saat < "12:00":
                    ihlaller.append(f"{p['tarih']} – {ders}: teslim/sınav günü sabah {s_saat}, "
                                    "o güne görev konmamalı")
                break
    for gun, toplam in sorted(gunluk.items()):
        if toplam > gunluk_saat + 0.01:
            ihlaller.append(f"{gun}: toplam {toplam:g} saat, günlük sınır {gunluk_saat:g} saat")
    for ders, (s_tarih, _) in son.items():
        if s_tarih >= bugun and not any(_ders_eslesir(p.get("ders", ""), ders) for p in plan):
            ihlaller.append(f"{ders} için planda hiç görev yok")
    return ihlaller


def _parse_plan(text: str):
    try:
        data = parse_json(text)
        if isinstance(data, list):
            data = {"plan": data}
        p = Plan.model_validate(data)
        return [x.model_dump() for x in p.plan], p.notlar, True
    except (ValueError, ValidationError):
        return [], [], False


def _step(adimlar, ad, r):
    adimlar.append({"adim": ad, "latency": r.latency, "in": r.input_tokens,
                    "out": r.output_tokens, "cikti": r.text})


def _duyurular_metni(duyurular: list[dict]) -> str:
    return "\n\n---\n\n".join(f"(Yayın tarihi: {d.get('duyuru_tarihi', '?')})\n{d['metin']}"
                              for d in duyurular)


def plan_tek(llm, duyurular: list[dict], bugun: str, gunluk_saat: float,
             teslimler_kontrol: list[dict] | None = None) -> PlanResult:
    res = PlanResult()
    r = llm.chat([{"role": "user", "content": render(
        "plan_tek_user.md", bugun=bugun, gunluk_saat=gunluk_saat,
        duyurular=_duyurular_metni(duyurular))}], temperature=0.2)
    _step(res.adimlar, "tek prompt", r)
    res.plan, res.notlar, res.json_ok = _parse_plan(r.text)
    res.teslimler = teslimler_kontrol or []
    res.ihlaller = res.ihlaller_ilk = validate_plan(res.plan, res.teslimler, bugun, gunluk_saat)
    return res


def plan_zincir(llm, duyurular: list[dict], bugun: str, gunluk_saat: float,
                teslimler_kontrol: list[dict] | None = None, duzelt: bool = True) -> PlanResult:
    res = PlanResult()

    # 1) Bilgi çıkarımı
    teslimler = []
    for d in duyurular:
        e = extract(llm, d["metin"], "v3", d.get("duyuru_tarihi"))
        res.adimlar.append({"adim": f"1-çıkarım ({d.get('id', '')})", "latency": e.latency,
                            "in": e.input_tokens, "out": e.output_tokens, "cikti": e.raw})
        if e.data and e.data.get("son_tarih") and e.data["son_tarih"] >= bugun:
            teslimler.append({k: e.data.get(k) for k in
                              ("ders", "tur", "baslik", "son_tarih", "saat", "gereksinimler",
                               "degerlendirme")})
    res.teslimler = teslimler
    if not teslimler:
        res.notlar = ["Bugünden sonra tarihli teslim veya sınav bulunamadı."]
        return res
    teslim_json = json.dumps(teslimler, ensure_ascii=False, indent=1)

    # 2) Görev ayrıştırma
    r = llm.chat([{"role": "system", "content": render("plan_zincir_1_gorev_system.md")},
                  {"role": "user", "content": render("plan_zincir_1_gorev_user.md",
                                                     bugun=bugun, teslimler=teslim_json)}],
                 json_mode=True, temperature=0.2)
    _step(res.adimlar, "2-görev ayrıştırma", r)
    try:
        res.gorevler = parse_json(r.text).get("gorevler", [])
    except (ValueError, AttributeError):
        res.json_ok = False
        return res

    # 3) Takvimleme
    ozet = json.dumps([{k: t[k] for k in ("ders", "tur", "son_tarih", "saat")} for t in teslimler],
                      ensure_ascii=False)
    msgs = [{"role": "system", "content": render("plan_zincir_2_takvim_system.md", bugun=bugun,
                                                 gunluk_saat=gunluk_saat)},
            {"role": "user", "content": render("plan_zincir_2_takvim_user.md", teslimler=ozet,
                                               gorevler=json.dumps(res.gorevler,
                                                                   ensure_ascii=False))}]
    r = llm.chat(msgs, json_mode=True, temperature=0)
    _step(res.adimlar, "3-takvimleme", r)
    res.plan, res.notlar, res.json_ok = _parse_plan(r.text)

    # 4) Doğrulama (değerlendirmede bağımsız, doğru teslim listesi kullanılabilir)
    kontrol = teslimler_kontrol or teslimler
    res.ihlaller_ilk = validate_plan(res.plan, kontrol, bugun, gunluk_saat)
    res.ihlaller = res.ihlaller_ilk

    # 5) Düzeltme turu
    if duzelt and (res.ihlaller or not res.json_ok):
        hatalar = res.ihlaller or ["Çıktı geçerli JSON değildi."]
        msgs = msgs + [{"role": "assistant", "content": r.text},
                       {"role": "user", "content": render(
                           "plan_zincir_3_duzelt_user.md",
                           ihlaller="\n".join(f"- {h}" for h in hatalar))}]
        r2 = llm.chat(msgs, json_mode=True, temperature=0)
        _step(res.adimlar, "5-düzeltme", r2)
        plan2, notlar2, ok2 = _parse_plan(r2.text)
        if ok2:
            res.plan, res.notlar, res.json_ok = plan2, notlar2 or res.notlar, True
            res.ihlaller = validate_plan(res.plan, kontrol, bugun, gunluk_saat)
    return res
