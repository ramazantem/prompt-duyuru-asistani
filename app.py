"""Akademik Duyuru Asistanı – Streamlit web uygulaması.

Çalıştırma:  streamlit run app.py
"""
import datetime as dt
import json
import os
import sys

import pandas as pd
import streamlit as st

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))

import extraction  # noqa: E402
import planner  # noqa: E402
import rag  # noqa: E402
from llm import DEFAULT_MODEL, LLMClient  # noqa: E402
from prompts import list_prompts, load  # noqa: E402

st.set_page_config(page_title="Akademik Duyuru Asistanı", page_icon="🎓", layout="wide")

TUR_ETIKET = {"proje": "🛠️ Proje", "sinav": "📝 Sınav", "odev": "📚 Ödev", "diger": "ℹ️ Bilgilendirme"}
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


# ------------------------------------------------------------------ yardımcılar
@st.cache_data
def ornek_duyurular():
    with open(os.path.join(ROOT, "data", "test", "extraction_testset.json"), encoding="utf-8") as f:
        return {t["id"]: {"id": t["id"], "baslik": t["baslik"], "metin": t["metin"],
                          "duyuru_tarihi": t["duyuru_tarihi"]} for t in json.load(f)}


def kutuphane():
    if "kutuphane" not in st.session_state:
        st.session_state.kutuphane = dict(ornek_duyurular())
    return st.session_state.kutuphane


def get_llm():
    if os.getenv("LLM_MOCK"):  # yalnızca geliştirme/test için
        from mock_llm import MockLLM
        with open(os.path.join(ROOT, "data", "test", "extraction_testset.json"), encoding="utf-8") as f:
            return MockLLM(json.load(f))
    key = st.session_state.get("api_key") or os.getenv("GEMINI_API_KEY") or os.getenv("LLM_API_KEY")
    model = st.session_state.get("model") or DEFAULT_MODEL
    if not key:
        return None
    sig = (key, model)
    if st.session_state.get("_llm_sig") != sig:
        st.session_state._llm = LLMClient(api_key=key, model=model, rpm=float(os.getenv("LLM_RPM", "5")))
        st.session_state._llm_sig = sig
    return st.session_state._llm


def llm_gerekli():
    llm = get_llm()
    if llm is None:
        st.warning("Önce soldaki menüden Gemini API anahtarınızı girin "
                   "(veya `.env` dosyasına `GEMINI_API_KEY=...` ekleyin).")
    return llm


@st.cache_resource
def retriever_olustur(_docs_key: str, docs_json: str):
    docs = json.loads(docs_json)
    return rag.Retriever().build([{"id": d["id"], "metin": d["metin"]} for d in docs])


def get_retriever():
    docs = list(kutuphane().values())
    key = ",".join(sorted(d["id"] for d in docs))
    return retriever_olustur(key, json.dumps(docs, ensure_ascii=False))


def kalan_gun(tarih: str | None, bugun: dt.date):
    if not tarih:
        return None
    try:
        return (dt.date.fromisoformat(tarih) - bugun).days
    except ValueError:
        return None


def tarih_tr(tarih: str | None):
    if not tarih:
        return "—"
    try:
        d = dt.date.fromisoformat(tarih)
        aylar = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
                 "Eylül", "Ekim", "Kasım", "Aralık"]
        return f"{d.day} {aylar[d.month - 1]} {d.year} {GUNLER[d.weekday()]}"
    except ValueError:
        return tarih


def duyuru_karti(data: dict, bugun: dt.date):
    if not data:
        st.error("Model geçerli bir çıktı üretemedi.")
        return
    st.markdown(f"#### {data.get('ders', '?')}")
    st.caption(f"{TUR_ETIKET.get(data.get('tur'), data.get('tur'))} · {data.get('baslik', '')}")
    k = kalan_gun(data.get("son_tarih"), bugun)
    c1, c2, c3 = st.columns(3)
    c1.metric("Son tarih", tarih_tr(data.get("son_tarih")))
    c2.metric("Saat", data.get("saat") or "—")
    if k is None:
        c3.metric("Kalan süre", "—")
    elif k < 0:
        c3.metric("Kalan süre", "Geçti", f"{-k} gün önce", delta_color="off")
    else:
        c3.metric("Kalan süre", f"{k} gün", "Acil!" if k <= 3 else None, delta_color="inverse")
    c4, c5 = st.columns(2)
    c4.markdown(f"**Teslim:** {data.get('teslim_yontemi') or '—'}"
                + (f" · `{data['teslim_adresi']}`" if data.get("teslim_adresi") else ""))
    g = data.get("grup_buyuklugu_max")
    c5.markdown(f"**Grup:** {'Bireysel' if g == 1 else f'En fazla {g} kişi' if g else '—'}")
    if data.get("gereksinimler"):
        st.markdown("**Yapılacaklar**")
        for x in data["gereksinimler"]:
            st.markdown(f"- {x}")
    if data.get("degerlendirme"):
        st.markdown("**Değerlendirme**")
        df = pd.DataFrame(data["degerlendirme"])
        st.dataframe(df, hide_index=True, width="stretch")
    if data.get("onemli_notlar"):
        st.markdown("**⚠️ Önemli notlar**")
        for x in data["onemli_notlar"]:
            st.markdown(f"- {x}")


# ------------------------------------------------------------------ kenar çubuğu
with st.sidebar:
    st.header("⚙️ Ayarlar")
    env_key = os.getenv("GEMINI_API_KEY") or os.getenv("LLM_API_KEY")
    if env_key:
        st.success("API anahtarı `.env` dosyasından yüklendi.")
    else:
        st.text_input("Gemini API anahtarı", type="password", key="api_key",
                      help="https://aistudio.google.com/apikey adresinden ücretsiz alınabilir. "
                           "Anahtar yalnızca bu oturumda tutulur.")
    modeller = [os.getenv("LLM_MODEL", DEFAULT_MODEL), "gemini-3.8-flash", "gemini-3.5-flash-lite"]
    st.selectbox("Model", list(dict.fromkeys(modeller)), key="model")
    bugun = st.date_input("Bugünün tarihi", dt.date.today(), format="DD.MM.YYYY")
    st.divider()
    st.markdown(f"**📚 Duyuru kütüphanesi:** {len(kutuphane())} duyuru")
    st.caption("Analiz sekmesinden yeni duyuru ekleyebilirsiniz. Soru-cevap ve plan bu "
               "kütüphaneyi kullanır.")

st.title("🎓 Akademik Duyuru Asistanı")
st.caption("Ders duyurularından son tarihleri çıkarır, çalışma planı hazırlar ve sorularınızı "
           "duyurulara dayanarak yanıtlar · Prompt Engineering Dönem Projesi")

tab1, tab2, tab3, tab4, tab5 = st.tabs(["📋 Duyuru analizi", "🗓️ Çalışma planı", "💬 Soru-cevap",
                                        "🧪 Test sonuçları", "📝 Promptlar"])

# ------------------------------------------------------------------ 1) analiz
with tab1:
    kaynak = st.radio("Duyuru kaynağı", ["Örnek duyuru seç", "Kendi duyurumu yapıştır"],
                      horizontal=True)
    if kaynak == "Örnek duyuru seç":
        secim = st.selectbox("Duyuru", list(kutuphane()),
                             format_func=lambda i: kutuphane()[i]["baslik"])
        metin = kutuphane()[secim]["metin"]
        yayin = kutuphane()[secim]["duyuru_tarihi"]
        with st.expander("Duyuru metni"):
            st.text(metin)
    else:
        metin = st.text_area("Duyuru metni", height=220,
                             placeholder="Canvas / e-posta duyurusunu buraya yapıştırın…")
        yayin = st.date_input("Duyurunun yayımlandığı tarih", bugun, format="DD.MM.YYYY",
                              key="yayin").isoformat()

    c1, c2 = st.columns([2, 1])
    surum = c1.radio("Prompt sürümü", list(extraction.VERSIONS), index=2, horizontal=True,
                     format_func=lambda v: f"{v} – {extraction.VERSIONS[v]}")
    karsilastir = c2.checkbox("Üç sürümü yan yana karşılaştır")

    if st.button("🔍 Analiz et", type="primary", disabled=not metin.strip()):
        llm = llm_gerekli()
        if llm:
            surumler = list(extraction.VERSIONS) if karsilastir else [surum]
            cols = st.columns(len(surumler))
            for col, v in zip(cols, surumler):
                with col:
                    if len(surumler) > 1:
                        st.markdown(f"##### {v} – {extraction.VERSIONS[v]}")
                    try:
                        with st.spinner(f"{v} çalışıyor…"):
                            r = extraction.extract(llm, metin, v, yayin)
                    except RuntimeError as e:
                        st.error(str(e)); continue
                    durum = ("✅ Şemaya uygun" if r.schema_ok else
                             "⚠️ JSON geçerli ama şemaya uymuyor" if r.json_ok else "❌ Geçersiz JSON")
                    st.caption(f"{durum} · {r.llm_calls} LLM çağrısı · {r.latency:.1f} sn · "
                               f"{r.input_tokens + r.output_tokens} token")
                    if r.schema_ok:
                        duyuru_karti(r.data, bugun)
                        st.session_state.son_analiz = {"metin": metin, "yayin": yayin, "data": r.data}
                    elif r.data:
                        st.json(r.data)
                    for e in r.errors:
                        st.caption(f"• {e}")
                    with st.expander("Ham model çıktısı"):
                        st.code(r.raw, language="json")
                    with st.expander(f"Modele gönderilen mesajlar ({len(r.messages)})"):
                        for m in r.messages:
                            st.markdown(f"**{m['role']}**")
                            st.text(m["content"][:3000])

    if kaynak == "Kendi duyurumu yapıştır" and st.session_state.get("son_analiz"):
        sa = st.session_state.son_analiz
        if st.button("➕ Bu duyuruyu kütüphaneye ekle"):
            yeni_id = f"kullanici_{len(kutuphane()) + 1}"
            baslik = f"{sa['data'].get('ders', 'Duyuru')} – {sa['data'].get('baslik', '')}"
            kutuphane()[yeni_id] = {"id": yeni_id, "baslik": baslik, "metin": sa["metin"],
                                    "duyuru_tarihi": sa["yayin"]}
            st.success(f"Eklendi: {baslik}")

# ------------------------------------------------------------------ 2) plan
with tab2:
    st.write("Seçtiğiniz duyurulardaki teslim ve sınavlara göre günlük çalışma planı hazırlanır.")
    varsayilan = [i for i in ("ml_proje", "ml_final", "pe_proje", "pe_final") if i in kutuphane()]
    secilen = st.multiselect("Duyurular", list(kutuphane()), default=varsayilan,
                             format_func=lambda i: kutuphane()[i]["baslik"])
    c1, c2 = st.columns(2)
    gunluk = c1.slider("Günde en fazla kaç saat çalışabilirsiniz?", 1, 12, 6)
    yontem = c2.radio("Yöntem", list(planner.VERSIONS), index=1,
                      format_func=lambda v: planner.VERSIONS[v], horizontal=True)
    if st.button("🗓️ Plan oluştur", type="primary", disabled=not secilen):
        llm = llm_gerekli()
        if llm:
            docs = [kutuphane()[i] for i in secilen]
            try:
                with st.status("Plan hazırlanıyor…", expanded=True) as status:
                    if yontem == "zincir":
                        st.write(f"1️⃣ {len(docs)} duyurudan bilgi çıkarılıyor (extraction v3)…")
                        st.write("2️⃣ Teslimler alt görevlere bölünüyor…")
                        st.write("3️⃣ Görevler takvime yerleştiriliyor…")
                        st.write("4️⃣ Kısıtlar kontrol ediliyor, gerekirse düzeltiliyor…")
                        r = planner.plan_zincir(llm, docs, bugun.isoformat(), gunluk)
                    else:
                        r = planner.plan_tek(llm, docs, bugun.isoformat(), gunluk)
                    status.update(label=f"Plan hazır · {r.llm_calls} LLM çağrısı · {r.latency:.0f} sn",
                                  state="complete")
            except RuntimeError as e:
                st.error(str(e)); r = None
            if r:
                if r.teslimler:
                    st.markdown("**Tespit edilen teslim ve sınavlar**")
                    tdf = pd.DataFrame([{"Ders": t["ders"], "Tür": TUR_ETIKET.get(t.get("tur"), ""),
                                         "Tarih": tarih_tr(t["son_tarih"]), "Saat": t.get("saat") or "—",
                                         "Kalan gün": kalan_gun(t["son_tarih"], bugun)} for t in r.teslimler])
                    st.dataframe(tdf, hide_index=True, width="stretch")
                if r.ihlaller_ilk and r.ihlaller != r.ihlaller_ilk:
                    st.info(f"İlk planda {len(r.ihlaller_ilk)} kısıt ihlali bulundu ve model tarafından "
                            f"düzeltildi (kalan: {len(r.ihlaller)}).")
                if r.ihlaller:
                    st.warning("Planda kalan kısıt ihlalleri:\n\n" + "\n".join(f"- {h}" for h in r.ihlaller))
                elif r.teslimler:
                    st.success("Plan tüm kısıtlara uyuyor ✅ (son tarihler, günlük saat sınırı, kapsam)")
                if r.plan:
                    df = pd.DataFrame(r.plan).sort_values("tarih")
                    df["gün"] = df["tarih"].map(lambda t: tarih_tr(t))
                    for gun, g in df.groupby("tarih", sort=True):
                        with st.container(border=True):
                            st.markdown(f"**{tarih_tr(gun)}** · toplam {g['saat'].sum():g} saat")
                            for _, row in g.iterrows():
                                st.markdown(f"- **{row['ders']}** – {row['gorev']} *({row['saat']:g} sa)*")
                    st.download_button("Planı CSV olarak indir",
                                       df[["tarih", "ders", "gorev", "saat"]].to_csv(index=False).encode("utf-8"),
                                       "calisma_plani.csv", "text/csv")
                elif not r.json_ok:
                    st.error("Model geçerli bir plan üretemedi.")
                for n in r.notlar:
                    st.markdown(f"💡 {n}")
                with st.expander("Zincirin adımları ve ham çıktılar"):
                    for a in r.adimlar:
                        st.markdown(f"**{a['adim']}** · {a['latency']:.1f} sn · {a['in'] + a['out']} token")
                        st.code(a["cikti"][:2500], language="json")

# ------------------------------------------------------------------ 3) soru-cevap
with tab3:
    c1, c2 = st.columns([3, 1])
    rag_surum = c1.radio("Prompt sürümü", list(rag.VERSIONS), index=2, horizontal=True,
                         format_func=lambda v: f"{v} – {rag.VERSIONS[v]}", key="rag_surum")
    if c2.button("Sohbeti temizle"):
        st.session_state.sohbet = []
    st.caption("Örnek sorular: *PE projesi en fazla kaç kişilik?* · *ML final sınavı hangi salonda?* "
               "· *Dosya eki gönderebilir miyim?* · *Diferansiyel vizesi ne zaman?*")
    st.session_state.setdefault("sohbet", [])
    for m in st.session_state.sohbet:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("kaynaklar"):
                st.caption("Getirilen parçalar: " + ", ".join(f"{i} ({s:.2f})" for i, s in m["kaynaklar"]))
    soru = st.chat_input("Duyurular hakkında bir soru sorun…")
    if soru:
        st.session_state.sohbet.append({"role": "user", "content": soru})
        with st.chat_message("user"):
            st.markdown(soru)
        llm = llm_gerekli()
        if llm:
            with st.chat_message("assistant"):
                try:
                    with st.spinner("Duyurular aranıyor…"):
                        r = rag.answer(llm, get_retriever(), soru, rag_surum, bugun.isoformat())
                    st.markdown(r.answer)
                    if r.retrieved:
                        st.caption("Getirilen parçalar: " + ", ".join(f"{i} ({s:.2f})" for i, s in r.retrieved))
                    st.session_state.sohbet.append({"role": "assistant", "content": r.answer,
                                                    "kaynaklar": r.retrieved})
                except RuntimeError as e:
                    st.error(str(e))

# ------------------------------------------------------------------ 4) test sonuçları
with tab4:
    yol = os.path.join(ROOT, "reports", "sonuclar.json")
    md = os.path.join(ROOT, "reports", "TEST_SONUCLARI.md")
    if os.path.exists(yol):
        with open(yol, encoding="utf-8") as f:
            sonuc = json.load(f)
        meta = sonuc["meta"]
        if meta.get("mock"):
            st.warning("Bu sonuçlar sahte (mock) LLM ile üretilmiş; gerçek sonuçlar için "
                       "`python evaluate.py` çalıştırın.")
        st.caption(f"Model: `{meta['model']}` · {meta['tarih']}")
        S = sonuc["sonuclar"]
        if "cikarim" in S:
            st.subheader("1. Bilgi çıkarımı")
            st.dataframe(pd.DataFrame({v: {"Alan doğruluğu": x["alan_dogrulugu"],
                                           "Tamamen doğru duyuru": x["tam_dogru_duyuru"],
                                           "Şemaya uygun": x["sema_gecerli"],
                                           "Uydurulan alan": x["uydurma_toplam"],
                                           "Ort. süre (sn)": x["ort_sure_sn"]}
                                       for v, x in S["cikarim"].items()}), width="stretch")
            for fn in ("cikarim_ozet.png", "cikarim_alanlar.png"):
                p = os.path.join(ROOT, "reports", "figures", fn)
                if os.path.exists(p):
                    st.image(p)
        if "rag" in S:
            st.subheader("2. Soru-cevap (RAG)")
            st.dataframe(pd.DataFrame({v: {"Genel doğruluk": x["genel_dogruluk"],
                                           "Cevaplanabilir": x["cevaplanabilir_dogruluk"],
                                           "Doğru ret": x["cevaplanamaz_dogru_ret"],
                                           "Halüsinasyon": x["halusinasyon_orani"],
                                           "Doğru kaynak": x["kaynak_dogrulugu"]}
                                       for v, x in S["rag"].items() if v.startswith("v")}), width="stretch")
            p = os.path.join(ROOT, "reports", "figures", "rag_ozet.png")
            if os.path.exists(p):
                st.image(p)
        if "plan" in S:
            st.subheader("3. Çalışma planı")
            p = os.path.join(ROOT, "reports", "figures", "plan_ihlaller.png")
            if os.path.exists(p):
                st.image(p)
        if os.path.exists(md):
            with st.expander("Ayrıntılı rapor (TEST_SONUCLARI.md)"):
                st.markdown(open(md, encoding="utf-8").read().replace("](figures/", "](reports/figures/"))
    else:
        st.info("Henüz test çalıştırılmadı. Terminalde `python evaluate.py` komutunu çalıştırın.")

# ------------------------------------------------------------------ 5) promptlar
with tab5:
    st.markdown("""
Projede kullanılan tüm promptlar `prompts/` klasöründe düz metin olarak tutulur.

| Görev | v1 | v2 | v3 |
|---|---|---|---|
| **Bilgi çıkarımı** | Zero-shot | Role prompting + Structured Output (şema + kurallar + JSON modu) | v2 + Few-shot (3 örnek) + Self-correction |
| **Soru-cevap** | Bağlamsız zero-shot | Temel RAG | RAG + Role + Grounding kuralları + Few-shot + Kaynak gösterme |
| **Çalışma planı** | Tek prompt | – | Prompt Chaining (çıkarım → görev ayrıştırma → takvimleme → doğrulama → düzeltme) |
""")
    for name in list_prompts():
        with st.expander(name):
            st.code(load(name), language="json" if name.endswith(".json") else "markdown")
