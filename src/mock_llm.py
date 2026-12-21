"""Gerçek API olmadan uçtan uca test için sahte (mock) LLM.

Yalnızca kodun doğru çalıştığını kontrol etmek içindir (`python evaluate.py --mock`
ve `pytest`). Raporlanan test sonuçları gerçek LLM ile üretilir.
"""
import json
import re

from llm import LLMResponse


class MockLLM:
    model = "mock"

    def __init__(self, testset=None):
        self.testset = testset or []
        self.calls = 0

    def chat(self, messages, json_mode=False, temperature=None):
        self.calls += 1
        last = messages[-1]["content"]
        system = messages[0]["content"] if messages[0]["role"] == "system" else ""

        if "alt görevlere böl" in last:
            teslimler = json.loads(last.split("çıkarıldı):", 1)[1].split("Bunları", 1)[0])
            g = [{"ders": t["ders"], "gorev": f"{t['ders']} hazırlık", "tahmini_saat": 3,
                  "son_tarih": t["son_tarih"]} for t in teslimler]
            return LLMResponse(json.dumps({"gorevler": g}, ensure_ascii=False))
        if "takvime yerleştir" in last or "planı düzelt" in last or "çalışma planı hazırla" in last:
            today = re.search(r"(\d{4}-\d{2}-\d{2})", system or last).group(1)
            return LLMResponse(json.dumps({"plan": [{"tarih": today, "ders": "Mock", "gorev": "x",
                                                     "saat": 2}], "notlar": ["mock"]}))
        if "Soru:" in last or "sorum var" in last:
            m = re.search(r"\[duyuru: (\w+)\]", last)
            if m:
                return LLMResponse(f"Mock cevap. [Kaynak: {m.group(1)}]")
            return LLMResponse("Bu bilgi duyurularda yer almıyor.")
        for t in self.testset:
            if t["metin"][:80] in last:
                e = t["beklenen"]
                out = {"ders": e["ders"], "tur": e["tur"], "baslik": t["baslik"],
                       "son_tarih": e["son_tarih"], "saat": e["saat"],
                       "teslim_adresi": (e["teslim_adresi"] or [None])[0],
                       "grup_buyuklugu_max": e["grup_buyuklugu_max"],
                       "degerlendirme": ([{"kriter": "toplam", "puan": e["degerlendirme_toplam"]}]
                                         if e["degerlendirme_toplam"] else []),
                       "gereksinimler": [], "onemli_notlar": []}
                return LLMResponse(json.dumps(out, ensure_ascii=False))
        return LLMResponse('{"ders": "Bilinmeyen", "tur": "diger"}')
