# 🎓 Akademik Duyuru Asistanı

**Prompt Engineering – Dönem Projesi**

Üniversite öğrencileri dönem sonunda farklı derslerden gelen onlarca duyuruyu takip etmek zorunda kalıyor. Son tarihler, teslim adresleri, grup kuralları ve puanlama kriterleri uzun metinlerin içinde kayboluyor. Bu proje, büyük bir dil modeli (LLM) ve Prompt Engineering teknikleriyle bu sorunu çözen bir web uygulamasıdır. Uygulama:

1. **📋 Duyuruyu analiz eder:** Son tarih, saat, teslim yöntemi, grup büyüklüğü ve puanlama bilgilerini yapılandırılmış veriye dönüştürür.
2. **🗓️ Çalışma planı hazırlar:** Birden fazla dersin teslimlerini alt görevlere böler ve günlük saat sınırına uyan, son tarihleri aşmayan bir plan oluşturur.
3. **💬 Soruları yanıtlar:** *"Dosya eki gönderebilir miyim?"* gibi soruları yalnızca duyurulara dayanarak, kaynak göstererek yanıtlar. Bilgi yoksa uydurmaz, bunu açıkça söyler.

| | |
|---|---|
| **Tematik alan** | Eğitim / Akıllı asistanlar |
| **LLM** | Google Gemini (OpenAI uyumlu API). Testler `gemini-3.5-flash-lite` ile yapıldı; uygulama varsayılanı `gemini-3.8-flash`, `.env` içindeki `LLM_MODEL` ile değişir |
| **Teknikler** | Zero-shot · Few-shot · Role Prompting · Structured Output · Prompt Chaining · RAG · Self-correction |
| **Arayüz** | Streamlit |
| **Proje raporu** | [RAPOR.md](RAPOR.md) |
| **Test sonuçları** | [reports/TEST_SONUCLARI.md](reports/TEST_SONUCLARI.md) |
| **Promptlar** | [prompts/](prompts/) |

## 👥 Proje ekibi

| Ad Soyad | Öğrenci No |
|---|---|
| Ramazan Temel | 1306220093 |

## 🧠 Kullanılan Prompt Engineering teknikleri

| Teknik | Nerede | Dosya |
|---|---|---|
| **Zero-shot** | Karşılaştırma için temel (v1) sürümler | `extraction_v1_user.md`, `rag_v1_user.md` |
| **Role Prompting** | Tüm sistem promptları (akademik asistan, akademik danışman, akademik koç, takvim planlayıcı) | `*_system.md` |
| **Structured Output** | JSON şeması + Pydantic doğrulaması + JSON modu | `extraction_system.md`, `src/schemas.py` |
| **Few-shot** | 3 çözümlü duyuru örneği (çıkarım), 2 örnek cevap (RAG) | `extraction_fewshot.json`, `rag_v3_system.md` |
| **Self-correction** | Şema doğrulaması veya kısıt kontrolü başarısız olursa hata modele geri gönderilir | `extraction_fix.md`, `plan_zincir_3_duzelt_user.md` |
| **Prompt Chaining** | Çıkarım → görev ayrıştırma → takvimleme → doğrulama → düzeltme | `plan_zincir_*.md`, `src/planner.py` |
| **RAG** | TF-IDF (karakter n-gram) ile duyuru parçası getirme + dayanaklı (grounded) cevap | `rag_v*.md`, `src/rag.py` |

## 📊 Test ve prompt optimizasyonu

Her görev için prompt sürümleri **etiketli test setleri** üzerinde otomatik olarak karşılaştırılır:

| Görev | Test seti | Ölçütler |
|---|---|---|
| Bilgi çıkarımı | 12 duyuru (4 gerçek + 8 zorlayıcı sentetik) × 7 alan | Alan doğruluğu, JSON/şema geçerliliği, uydurulan alan sayısı |
| Soru-cevap | 16 soru (12 cevaplanabilir + 4 cevabı duyurularda olmayan) | Doğruluk, doğru ret (halüsinasyon), doğru kaynak gösterme |
| Çalışma planı | 2 senaryo | Kısıt ihlali sayısı (geç kalan görev, günlük saat aşımı, eksik ders) |

Zorlayıcı test durumları: göreli tarih (*"önümüzdeki hafta Cuma"*), ertelenmiş sınav (eski ve yeni tarih aynı metinde), yılı yazılmamış tarih, saati belirtilmemiş sınav (saat uydurulmamalı), teslim içermeyen duyuru ve İngilizce duyuru.

Sonuçlar: **[reports/TEST_SONUCLARI.md](reports/TEST_SONUCLARI.md)** · Ayrıntılı analiz: **[RAPOR.md](RAPOR.md)**

## 🗂️ Proje yapısı

```
├── app.py                  # Streamlit web uygulaması
├── evaluate.py             # Prompt sürümlerini test eden ve karşılaştıran betik
├── prompts/                # TÜM promptlar (düz metin)
├── src/
│   ├── llm.py              # LLM istemcisi (önbellek, hız sınırı, yeniden deneme)
│   ├── schemas.py          # Pydantic çıktı şemaları
│   ├── prompts.py          # Prompt şablonu yükleme/doldurma
│   ├── extraction.py       # Görev 1: bilgi çıkarımı (v1, v2, v3)
│   ├── rag.py              # Görev 2: retriever + soru-cevap (v1, v2, v3)
│   ├── planner.py          # Görev 3: tek prompt vs prompt zinciri + doğrulama
│   ├── scoring.py          # Otomatik puanlama
│   └── mock_llm.py         # API'siz test için sahte LLM
├── data/
│   ├── duyurular/          # Uygulamanın ve RAG'in kullandığı duyurular
│   └── test/               # Etiketli test setleri
├── reports/                # Test sonuçları, grafikler, ham model çıktıları
└── tests/                  # API gerektirmeyen birim testleri (pytest)
```

## 🚀 Kurulum ve çalıştırma

Python 3.10 veya üstü gereklidir.

```bash
git clone https://github.com/ramazantem/prompt-duyuru-asistani.git
cd prompt-duyuru-asistani
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # .env dosyasına Gemini API anahtarınızı yazın
streamlit run app.py
```

API anahtarı [Google AI Studio](https://aistudio.google.com/apikey) üzerinden ücretsiz alınabilir. Anahtar `.env` dosyası yerine uygulamanın kenar çubuğuna da girilebilir.

**Testleri çalıştırmak için:**

```bash
python evaluate.py          # tüm prompt sürümlerini test eder (~15-20 dk, ücretsiz katman hız sınırı nedeniyle)
pytest -q                   # API gerektirmeyen birim testleri
```

LLM yanıtları `.cache/` klasöründe saklanır. Betik yarıda kesilirse kaldığı yerden devam eder.

**Başka bir LLM ile kullanmak:** `.env` dosyasında `LLM_BASE_URL`, `LLM_MODEL` ve `LLM_API_KEY` değiştirilerek OpenAI, Groq veya yerel Ollama gibi OpenAI uyumlu herhangi bir servis kullanılabilir.
