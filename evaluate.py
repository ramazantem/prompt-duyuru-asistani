"""Prompt sürümlerini test setleri üzerinde çalıştırır ve karşılaştırır.

Kullanım:
    python evaluate.py                 # tüm testler (gerçek LLM, .env gerekir)
    python evaluate.py --gorev cikarim # yalnızca bilgi çıkarımı
    python evaluate.py --gorev rag     # yalnızca soru-cevap
    python evaluate.py --gorev plan    # yalnızca çalışma planı
    python evaluate.py --mock          # API olmadan kodu test et (sonuçlar anlamsızdır)

Çıktılar (reports/):
    sonuclar.json          tüm metrikler ve vaka bazlı sonuçlar
    TEST_SONUCLARI.md      okunabilir rapor (tablolar + hatalı vakalar)
    ham_ciktilar/*.jsonl   modelin her vaka için ürettiği ham çıktı
    figures/*.png          karşılaştırma grafikleri

LLM yanıtları .cache/ klasöründe saklanır; betik yarıda kesilirse tekrar
çalıştırıldığında kaldığı yerden hızla devam eder.
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))

import extraction  # noqa: E402
import planner  # noqa: E402
import rag  # noqa: E402
from scoring import FIELD_LABELS, FIELDS, score_extraction, score_rag, uydurma_sayisi  # noqa: E402

REP = os.path.join(ROOT, "reports")
RAW = os.path.join(REP, "ham_ciktilar")
FIG = os.path.join(REP, "figures")
for d in (REP, RAW, FIG):
    os.makedirs(d, exist_ok=True)


def load(name):
    with open(os.path.join(ROOT, "data", "test", name), encoding="utf-8") as f:
        return json.load(f)


def progress(i, n, label):
    print(f"\r  [{i}/{n}] {label:<60}", end="", flush=True)


# ---------------------------------------------------------------------------
def eval_cikarim(llm, testset, limit=None):
    print("\n▶ Görev 1: Bilgi çıkarımı (Structured Output)")
    items = testset[:limit] if limit else testset
    out = {}
    for v in extraction.VERSIONS:
        rows, raw_f = [], open(os.path.join(RAW, f"cikarim_{v}.jsonl"), "w", encoding="utf-8")
        for i, t in enumerate(items, 1):
            progress(i, len(items), f"{v} – {t['id']}")
            r = extraction.extract(llm, t["metin"], v, t["duyuru_tarihi"])
            s = score_extraction(r.data, t["beklenen"])
            rows.append({"id": t["id"], "skor": s, "uydurma": uydurma_sayisi(r.data, t["beklenen"], s),
                         "json_ok": r.json_ok, "schema_ok": r.schema_ok, "llm_calls": r.llm_calls,
                         "latency": r.latency, "tokens": r.input_tokens + r.output_tokens,
                         "tahmin": r.data, "beklenen": t["beklenen"]})
            raw_f.write(json.dumps({"id": t["id"], "cikti": r.raw, "hatalar": r.errors},
                                   ensure_ascii=False) + "\n")
        raw_f.close()
        n = len(rows)
        alan = {f: sum(r["skor"][f] for r in rows) / n for f in FIELDS}
        out[v] = {
            "ad": extraction.VERSIONS[v],
            "alan_dogrulugu": round(sum(alan.values()) / len(FIELDS), 4),
            "alan_bazinda": {f: round(x, 4) for f, x in alan.items()},
            "tam_dogru_duyuru": round(sum(all(r["skor"].values()) for r in rows) / n, 4),
            "json_gecerli": round(sum(r["json_ok"] for r in rows) / n, 4),
            "sema_gecerli": round(sum(r["schema_ok"] for r in rows) / n, 4),
            "uydurma_toplam": sum(r["uydurma"] for r in rows),
            "duzeltme_turu": sum(r["llm_calls"] > 1 for r in rows),
            "ort_sure_sn": round(sum(r["latency"] for r in rows) / n, 2),
            "ort_token": round(sum(r["tokens"] for r in rows) / n),
            "vakalar": rows,
        }
        print(f"\r  {v}: alan doğruluğu %{100 * out[v]['alan_dogrulugu']:.1f} | "
              f"tam doğru %{100 * out[v]['tam_dogru_duyuru']:.0f} | "
              f"şema %{100 * out[v]['sema_gecerli']:.0f} | uydurma {out[v]['uydurma_toplam']}" + " " * 20)
    return out


# ---------------------------------------------------------------------------
def eval_rag(llm, qs, limit=None):
    print("\n▶ Görev 2: Soru-cevap (RAG)")
    retr = rag.Retriever().build(rag.Retriever.load_dir(os.path.join(ROOT, "data", "duyurular")))
    items = qs[:limit] if limit else qs
    # Retriever başarımı (LLM'den bağımsız): beklenen duyuru ilk k parçada mı?
    hit = [q for q in items if q["kaynak"]]
    hits_at_k = sum(any(c.doc_id in q["kaynak"] for c, _ in retr.search(q["soru"], 4))
                    for q in hit) / max(1, len(hit))
    out = {"retriever_hit_at_4": round(hits_at_k, 4), "parca_sayisi": len(retr.chunks)}
    for v in rag.VERSIONS:
        rows, raw_f = [], open(os.path.join(RAW, f"rag_{v}.jsonl"), "w", encoding="utf-8")
        for i, q in enumerate(items, 1):
            progress(i, len(items), f"{v} – {q['id']}")
            r = rag.answer(llm, retr, q["soru"], v, bugun="2026-12-21")
            s = score_rag(r.answer, q)
            rows.append({"id": q["id"], "soru": q["soru"], "cevap": r.answer,
                         "getirilen": r.retrieved, **s, "latency": r.latency,
                         "tokens": r.input_tokens + r.output_tokens})
            raw_f.write(json.dumps({"id": q["id"], "soru": q["soru"], "cevap": r.answer,
                                    "getirilen": r.retrieved}, ensure_ascii=False) + "\n")
        raw_f.close()
        cev = [r for r in rows if r["cevaplanabilir"]]
        ret = [r for r in rows if not r["cevaplanabilir"]]
        out[v] = {
            "ad": rag.VERSIONS[v],
            "genel_dogruluk": round(sum(r["dogru"] for r in rows) / len(rows), 4),
            "cevaplanabilir_dogruluk": round(sum(r["dogru"] for r in cev) / max(1, len(cev)), 4),
            "cevaplanamaz_dogru_ret": round(sum(r["dogru"] for r in ret) / max(1, len(ret)), 4),
            "halusinasyon_orani": round(sum(not r["ret"] for r in ret) / max(1, len(ret)), 4),
            "kaynak_dogrulugu": round(sum(bool(r["kaynak_dogru"]) for r in cev) / max(1, len(cev)), 4),
            "ort_sure_sn": round(sum(r["latency"] for r in rows) / len(rows), 2),
            "ort_token": round(sum(r["tokens"] for r in rows) / len(rows)),
            "vakalar": rows,
        }
        o = out[v]
        print(f"\r  {v}: genel %{100 * o['genel_dogruluk']:.0f} | cevaplanabilir "
              f"%{100 * o['cevaplanabilir_dogruluk']:.0f} | doğru ret %{100 * o['cevaplanamaz_dogru_ret']:.0f}"
              f" | kaynak %{100 * o['kaynak_dogrulugu']:.0f}" + " " * 20)
    return out


# ---------------------------------------------------------------------------
def eval_plan(llm, testset, senaryolar):
    print("\n▶ Görev 3: Çalışma planı (Prompt Chaining)")
    by_id = {t["id"]: t for t in testset}
    out = {}
    for s in senaryolar:
        docs = [{"id": i, "metin": by_id[i]["metin"], "duyuru_tarihi": by_id[i]["duyuru_tarihi"]}
                for i in s["duyurular"]]
        # Değerlendirme için doğru (etiketli) teslim listesi: iki yaklaşım aynı ölçütle sınanır
        dogru_teslimler = [{"ders": by_id[i]["beklenen"]["ders"], "son_tarih": by_id[i]["beklenen"]["son_tarih"],
                            "saat": by_id[i]["beklenen"]["saat"]} for i in s["duyurular"]]
        out[s["id"]] = {"aciklama": s["aciklama"], "bugun": s["bugun"], "gunluk_saat": s["gunluk_saat"]}
        for v, fn in (("tek", planner.plan_tek), ("zincir", planner.plan_zincir)):
            print(f"  {s['id']} – {v} ...", end="", flush=True)
            r = fn(llm, docs, s["bugun"], s["gunluk_saat"], teslimler_kontrol=dogru_teslimler)
            out[s["id"]][v] = {"json_ok": r.json_ok, "gorev_sayisi": len(r.plan),
                               "ihlal_ilk": len(r.ihlaller_ilk), "ihlal_son": len(r.ihlaller),
                               "ihlaller_ilk": r.ihlaller_ilk, "ihlaller": r.ihlaller,
                               "llm_calls": r.llm_calls, "sure_sn": r.latency, "token": r.tokens,
                               "plan": r.plan, "notlar": r.notlar, "gorevler": r.gorevler}
            with open(os.path.join(RAW, f"plan_{s['id']}_{v}.json"), "w", encoding="utf-8") as f:
                json.dump({"plan": r.plan, "notlar": r.notlar, "gorevler": r.gorevler,
                           "ihlaller": r.ihlaller, "adimlar": r.adimlar}, f, ensure_ascii=False, indent=1)
            print(f" {len(r.plan)} satır, ihlal {len(r.ihlaller_ilk)} → {len(r.ihlaller)}, "
                  f"{r.llm_calls} çağrı")
    return out


# ---------------------------------------------------------------------------
def make_figures(res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    colors = ["#bdbdbd", "#6baed6", "#2171b5"]
    if "cikarim" in res:
        c = res["cikarim"]
        vs = list(c)
        fig, ax = plt.subplots(figsize=(11, 4.6))
        x = np.arange(len(FIELDS)); w = 0.26
        for j, v in enumerate(vs):
            vals = [c[v]["alan_bazinda"][f] for f in FIELDS]
            ax.bar(x + (j - 1) * w, vals, w, label=f"{v}: {c[v]['ad']}", color=colors[j])
        ax.set_xticks(x); ax.set_xticklabels([FIELD_LABELS[f] for f in FIELDS], fontsize=9)
        ax.set_ylim(0, 1.08); ax.set_ylabel("Doğruluk"); ax.legend(fontsize=8, loc="lower left")
        ax.set_title("Bilgi çıkarımı – alan bazında doğruluk")
        fig.tight_layout(); fig.savefig(os.path.join(FIG, "cikarim_alanlar.png"), dpi=130); plt.close(fig)

        mets = [("alan_dogrulugu", "Alan doğruluğu"), ("tam_dogru_duyuru", "Tamamen doğru duyuru"),
                ("json_gecerli", "Geçerli JSON"), ("sema_gecerli", "Şemaya uygun")]
        fig, ax = plt.subplots(figsize=(9, 4.3))
        x = np.arange(len(mets))
        for j, v in enumerate(vs):
            vals = [c[v][m] for m, _ in mets]
            b = ax.bar(x + (j - 1) * w, vals, w, label=v, color=colors[j])
            ax.bar_label(b, labels=[f"%{100 * q:.0f}" for q in vals], fontsize=8)
        ax.set_xticks(x); ax.set_xticklabels([l for _, l in mets]); ax.set_ylim(0, 1.12)
        ax.set_title("Bilgi çıkarımı – prompt sürümleri"); ax.legend()
        fig.tight_layout(); fig.savefig(os.path.join(FIG, "cikarim_ozet.png"), dpi=130); plt.close(fig)

    if "rag" in res:
        r = res["rag"]
        vs = [v for v in r if v.startswith("v")]
        mets = [("genel_dogruluk", "Genel doğruluk"), ("cevaplanabilir_dogruluk", "Cevaplanabilir\nsorularda doğruluk"),
                ("cevaplanamaz_dogru_ret", "Cevaplanamaz\nsorularda doğru ret"), ("kaynak_dogrulugu", "Doğru kaynak\ngösterme")]
        fig, ax = plt.subplots(figsize=(9.5, 4.5))
        x = np.arange(len(mets)); w = 0.26
        for j, v in enumerate(vs):
            vals = [r[v][m] for m, _ in mets]
            b = ax.bar(x + (j - 1) * w, vals, w, label=f"{v}: {r[v]['ad']}", color=colors[j])
            ax.bar_label(b, labels=[f"%{100 * q:.0f}" for q in vals], fontsize=8)
        ax.set_xticks(x); ax.set_xticklabels([l for _, l in mets], fontsize=9); ax.set_ylim(0, 1.15)
        ax.set_title("Soru-cevap (RAG) – prompt sürümleri"); ax.legend(fontsize=8, loc="upper left")
        fig.tight_layout(); fig.savefig(os.path.join(FIG, "rag_ozet.png"), dpi=130); plt.close(fig)

    if "plan" in res:
        p = res["plan"]
        sc = list(p)
        fig, ax = plt.subplots(figsize=(8, 4.2))
        x = np.arange(len(sc)); w = 0.27
        series = [("tek", "ihlal_son", "Tek prompt", "#bdbdbd"),
                  ("zincir", "ihlal_ilk", "Zincir (düzeltme öncesi)", "#6baed6"),
                  ("zincir", "ihlal_son", "Zincir (düzeltme sonrası)", "#2171b5")]
        for j, (v, k, lab, col) in enumerate(series):
            vals = [p[s][v][k] for s in sc]
            b = ax.bar(x + (j - 1) * w, vals, w, label=lab, color=col)
            ax.bar_label(b, fontsize=9)
        ax.set_xticks(x); ax.set_xticklabels([f"{s}\n({p[s]['aciklama'][:38]})" for s in sc], fontsize=8)
        ax.set_ylabel("Kısıt ihlali sayısı (az = iyi)"); ax.set_title("Çalışma planı – kısıt ihlalleri")
        ax.legend(fontsize=8)
        fig.tight_layout(); fig.savefig(os.path.join(FIG, "plan_ihlaller.png"), dpi=130); plt.close(fig)


# ---------------------------------------------------------------------------
def pct(x, raw=False):
    return f"%{100 * x:.1f}" if isinstance(x, float) and not raw else str(x)


def write_markdown(res, meta):
    L = ["# Test Sonuçları", "",
         f"- **Model:** `{meta['model']}`  ",
         f"- **Tarih:** {meta['tarih']}  ",
         f"- **Toplam LLM çağrısı:** {meta['llm_cagrisi']} (önbellekten gelenler dahil)  ",
         "", "> Bu dosya `python evaluate.py` tarafından otomatik üretilmiştir. "
         "Modelin her vaka için ürettiği ham çıktılar `reports/ham_ciktilar/` klasöründedir.", ""]
    if "cikarim" in res:
        c = res["cikarim"]
        L += ["## 1. Bilgi çıkarımı (12 duyuru × 7 alan)", "",
              "| Metrik | " + " | ".join(f"{v}: {c[v]['ad']}" for v in c) + " |",
              "|---|" + "---|" * len(c)]
        for k, lab in [("alan_dogrulugu", "Alan doğruluğu"), ("tam_dogru_duyuru", "Tüm alanları doğru duyuru"),
                       ("json_gecerli", "Geçerli JSON"), ("sema_gecerli", "Şemaya uygun çıktı"),
                       ("uydurma_toplam", "Uydurulan alan sayısı (halüsinasyon)"),
                       ("duzeltme_turu", "Öz-düzeltme tetiklenen vaka"),
                       ("ort_sure_sn", "Ort. süre (sn)"), ("ort_token", "Ort. token")]:
            L.append(f"| {lab} | " + " | ".join(pct(c[v][k], k.startswith("ort_")) for v in c) + " |")
        L += ["", "**Alan bazında doğruluk**", "",
              "| Alan | " + " | ".join(c) + " |", "|---|" + "---|" * len(c)]
        for f in FIELDS:
            L.append(f"| {FIELD_LABELS[f]} | " + " | ".join(pct(c[v]["alan_bazinda"][f]) for v in c) + " |")
        L += ["", "![](figures/cikarim_ozet.png)", "", "![](figures/cikarim_alanlar.png)", "",
              "**Hatalı alanlar (vaka bazında)**", "", "| Vaka | " + " | ".join(c) + " |",
              "|---|" + "---|" * len(c)]
        ids = [r["id"] for r in c[list(c)[0]]["vakalar"]]
        for i, vid in enumerate(ids):
            cells = []
            for v in c:
                row = c[v]["vakalar"][i]
                wrong = [f for f in FIELDS if not row["skor"][f]]
                cells.append("✅" if not wrong else "❌ " + ", ".join(FIELD_LABELS[f] for f in wrong))
            L.append(f"| {vid} | " + " | ".join(cells) + " |")
    if "rag" in res:
        r = res["rag"]
        vs = [v for v in r if v.startswith("v")]
        L += ["", f"## 2. Soru-cevap / RAG ({len(r[vs[0]]['vakalar'])} soru)", "",
              f"Retriever başarımı (beklenen duyuru ilk 4 parçada): **{pct(r['retriever_hit_at_4'])}** "
              f"({r['parca_sayisi']} parça)", "",
              "| Metrik | " + " | ".join(f"{v}: {r[v]['ad']}" for v in vs) + " |", "|---|" + "---|" * len(vs)]
        for k, lab in [("genel_dogruluk", "Genel doğruluk"), ("cevaplanabilir_dogruluk", "Cevaplanabilir sorularda doğruluk"),
                       ("cevaplanamaz_dogru_ret", "Cevaplanamaz sorularda doğru ret"),
                       ("halusinasyon_orani", "Halüsinasyon oranı (cevaplanamaz sorular)"),
                       ("kaynak_dogrulugu", "Doğru kaynak gösterme"), ("ort_sure_sn", "Ort. süre (sn)"),
                       ("ort_token", "Ort. token")]:
            L.append(f"| {lab} | " + " | ".join(pct(r[v][k], k.startswith("ort_")) for v in vs) + " |")
        L += ["", "![](figures/rag_ozet.png)", "", "**Vaka bazında sonuçlar**", "",
              "| Soru | " + " | ".join(vs) + " |", "|---|" + "---|" * len(vs)]
        for i, row in enumerate(r[vs[0]]["vakalar"]):
            soru = row["soru"] + ("" if row["cevaplanabilir"] else " *(cevaplanamaz)*")
            L.append(f"| {soru} | " + " | ".join("✅" if r[v]["vakalar"][i]["dogru"] else "❌" for v in vs) + " |")
    if "plan" in res:
        p = res["plan"]
        L += ["", "## 3. Çalışma planı (Prompt Chaining)", "",
              "| Senaryo | Yaklaşım | Geçerli JSON | Plan satırı | İhlal (ilk) | İhlal (son) | LLM çağrısı | Süre (sn) | Token |",
              "|---|---|---|---|---|---|---|---|---|"]
        for s in p:
            for v in ("tek", "zincir"):
                x = p[s][v]
                L.append(f"| {s} | {planner.VERSIONS[v]} | {'✅' if x['json_ok'] else '❌'} | {x['gorev_sayisi']} | "
                         f"{x['ihlal_ilk']} | {x['ihlal_son']} | {x['llm_calls']} | {x['sure_sn']} | {x['token']} |")
        L += ["", "![](figures/plan_ihlaller.png)", ""]
        for s in p:
            for v in ("tek", "zincir"):
                if p[s][v]["ihlaller_ilk"]:
                    L += [f"**{s} – {v} – ilk plandaki ihlaller:**", ""] + [f"- {h}" for h in p[s][v]["ihlaller_ilk"]] + [""]
    with open(os.path.join(REP, "TEST_SONUCLARI.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gorev", choices=["cikarim", "rag", "plan", "hepsi"], default="hepsi")
    ap.add_argument("--mock", action="store_true", help="API olmadan sahte LLM ile çalıştır")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    testset = load("extraction_testset.json")
    if args.mock:
        from mock_llm import MockLLM
        llm = MockLLM(testset)
    else:
        from llm import LLMClient
        llm = LLMClient()
        n = {"cikarim": 12 * 3 + 3, "rag": 16 * 3, "plan": 2 + 4 + 2 * 4}
        tahmini = sum(v for k, v in n.items() if args.gorev in (k, "hepsi"))
        print(f"Model: {llm.model} | dakikada en fazla {llm.rpm:g} istek | ~{tahmini} çağrı "
              f"(~{tahmini * 60 / llm.rpm / 60:.0f} dk; önbellekteki yanıtlar anında gelir)")

    prev = os.path.join(REP, "sonuclar.json")
    res = {}
    if os.path.exists(prev) and args.gorev != "hepsi":
        with open(prev, encoding="utf-8") as f:
            res = json.load(f).get("sonuclar", {})

    t0 = time.time()
    if args.gorev in ("cikarim", "hepsi"):
        res["cikarim"] = eval_cikarim(llm, testset, args.limit)
    if args.gorev in ("rag", "hepsi"):
        res["rag"] = eval_rag(llm, load("rag_testset.json"), args.limit)
    if args.gorev in ("plan", "hepsi"):
        res["plan"] = eval_plan(llm, testset, load("plan_senaryolari.json"))

    meta = {"model": getattr(llm, "model", "?"), "tarih": time.strftime("%Y-%m-%d %H:%M"),
            "llm_cagrisi": getattr(llm, "calls", "-"), "sure_sn": round(time.time() - t0, 1),
            "mock": args.mock}
    with open(prev, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "sonuclar": res}, f, ensure_ascii=False, indent=1)
    make_figures(res)
    write_markdown(res, meta)
    print(f"\n✔ Bitti ({meta['sure_sn']} sn). Sonuçlar: reports/TEST_SONUCLARI.md")


if __name__ == "__main__":
    main()
