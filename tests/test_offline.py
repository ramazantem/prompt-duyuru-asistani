"""API gerektirmeyen birim testleri.  Çalıştırma: pytest -q"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

import extraction  # noqa: E402
import planner  # noqa: E402
import rag  # noqa: E402
from llm import parse_json  # noqa: E402
from mock_llm import MockLLM  # noqa: E402
from prompts import list_prompts, render  # noqa: E402
from scoring import score_extraction, score_rag  # noqa: E402

TESTSET = json.load(open(os.path.join(ROOT, "data/test/extraction_testset.json"), encoding="utf-8"))


def test_parse_json_kod_blogu():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('İşte sonuç: {"a": 2} umarım yardımcı olur') == {"a": 2}


def test_sablonlar_eksiksiz_doluyor():
    for name in list_prompts():
        if name.endswith(".md"):
            import re
            keys = set(re.findall(r"\{\{(\w+)\}\}", open(os.path.join(ROOT, "prompts", name), encoding="utf-8").read()))
            out = render(name, **{k: "X" for k in keys})
            assert "{{" not in out


def test_v3_fewshot_mesajlari():
    msgs = extraction.build_messages("v3", "duyuru", "2026-01-01")
    assert msgs[0]["role"] == "system"
    assert [m["role"] for m in msgs[1:7]] == ["user", "assistant"] * 3
    assert msgs[-1]["role"] == "user"


def test_fewshot_test_setinden_farkli():
    # Few-shot örnekleri test setinde olmamalı (veri sızıntısı önlemi)
    from prompts import fewshot_examples
    test_dersler = {t["beklenen"]["ders"] for t in TESTSET}
    for ex in fewshot_examples():
        assert ex["cikti"]["ders"] not in test_dersler


def test_puanlama_uydurmayi_yakalar():
    exp = {"ders": "Olasılık", "tur": "sinav", "son_tarih": "2026-12-03", "saat": None,
           "teslim_adresi": None, "grup_buyuklugu_max": None, "degerlendirme_toplam": None}
    pred = {"ders": "Olasılık ve İstatistik", "tur": "sinav", "son_tarih": "2026-12-03",
            "saat": "09:00", "degerlendirme": []}
    s = score_extraction(pred, exp)
    assert s["ders"] and s["son_tarih"] and not s["saat"]


def test_saat_normalizasyonu():
    exp = {"ders": "A", "tur": "odev", "son_tarih": None, "saat": "14:00", "teslim_adresi": None,
           "grup_buyuklugu_max": None, "degerlendirme_toplam": None}
    assert score_extraction({"ders": "A", "tur": "odev", "saat": "14.00"}, exp)["saat"]


def test_rag_ret_ve_kaynak():
    item = {"beklenen": [["iki", "2"]], "kaynak": ["pe_proje"]}
    s = score_rag("En fazla iki kişilik gruplar. [Kaynak: pe_proje]", item)
    assert s["dogru"] and s["kaynak_dogru"]
    s = score_rag("Bu bilgi duyurularda yer almıyor.", {"beklenen": None, "kaynak": []})
    assert s["dogru"] and s["ret"]


def test_retriever_dogru_duyuruyu_bulur():
    r = rag.Retriever().build(rag.Retriever.load_dir(os.path.join(ROOT, "data/duyurular")))
    top = r.search("Diferansiyel denklemler vizesi ertelendi mi?", 1)[0][0]
    assert top.doc_id == "dd_vize"


def test_plan_dogrulama():
    teslim = [{"ders": "Prompt Engineering", "son_tarih": "2026-12-30", "saat": "09:00"}]
    plan = [{"tarih": "2026-12-20", "ders": "Prompt Engineering", "gorev": "a", "saat": 2},
            {"tarih": "2026-12-30", "ders": "Prompt Engineering", "gorev": "b", "saat": 2},
            {"tarih": "2026-12-22", "ders": "Prompt Engineering", "gorev": "c", "saat": 9}]
    ih = planner.validate_plan(plan, teslim, "2026-12-21", 6)
    assert len(ih) == 3   # geçmiş tarih + sabah teslim günü + günlük sınır


def test_uctan_uca_mock():
    llm = MockLLM(TESTSET)
    t = TESTSET[0]
    r = extraction.extract(llm, t["metin"], "v3", t["duyuru_tarihi"])
    assert r.schema_ok and r.data["son_tarih"] == "2026-12-25"
    docs = [{"id": x["id"], "metin": x["metin"], "duyuru_tarihi": x["duyuru_tarihi"]} for x in TESTSET[:2]]
    p = planner.plan_zincir(llm, docs, "2026-12-21", 6)
    assert p.llm_calls >= 4
