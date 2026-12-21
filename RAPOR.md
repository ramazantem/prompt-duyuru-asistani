# Akademik Duyuru Asistanı — Prompt Engineering Dönem Projesi Raporu

**Ad Soyad:** Ramazan Temel  **Öğrenci No:** 1306220093
**Ders:** Prompt Engineering — İstanbul Üniversitesi-Cerrahpaşa
**GitHub:** https://github.com/ramazantem/prompt-duyuru-asistani
**Tarih:** 21 Aralık 2026

---

## 1. Özet

Bu projede, üniversite öğrencilerinin dönem sonunda farklı derslerden gelen duyuruları takip etme sorununu çözen bir yapay zekâ web uygulaması geliştirildi. Uygulama üç iş yapar: (1) duyuru metninden son tarih, saat, teslim adresi, grup büyüklüğü ve puanlama bilgisini yapılandırılmış veriye çevirir, (2) birden fazla dersin teslimleri için kısıtlara uyan bir çalışma planı üretir, (3) öğrencinin sorularını yalnızca duyurulara dayanarak ve kaynak göstererek cevaplar.

Projenin ağırlığı **prompt'ların ölçülerek iyileştirilmesindedir**. Her görev için prompt'un birden fazla sürümü yazıldı, etiketli test setlerinde otomatik puanlandı ve sonuçlar karşılaştırıldı. En önemli bulgular:

| Görev | En zayıf sürüm | En iyi sürüm |
|---|---|---|
| Bilgi çıkarımı (alan doğruluğu) | v1 zero-shot: %58,3 | v3: **%98,8** |
| Bilgi çıkarımı (tüm alanları doğru duyuru) | v1: %0 | v3: **%91,7** |
| Soru-cevap (genel doğruluk) | v1 bağlamsız: %62,5 | v2 / v3: **%100** |
| Soru-cevap (doğru kaynak gösterme) | v1 / v2: %0 | v3: **%100** |
| Çalışma planı (kısıt ihlali) | tek prompt: 1 ve 2 ihlal | prompt zinciri: **0 ve 0** |

---

## 2. Problem Tanımı ve Motivasyon

Dönem sonunda bir öğrenci aynı hafta içinde birçok farklı duyuru alır. Duyurular genelde serbest metindir; kritik bilgiler (son tarih, saat, "dosya eki gönderilmeyecek", "en fazla iki kişilik grup") paragrafların içinde kaybolur. Bir tarihin yanlış okunması teslimin kaçırılmasına yol açar.

Bu problem **gerçektir**: test setinin 4 duyurusu, bu dönemde dersin öğretim üyesinden alınan gerçek Canvas duyurularıdır (ML projesi, PE projesi, ML finali, PE finali). Geri kalan 8 duyuru, zor durumları (ertelenmiş sınav, göreli tarih, yılsız tarih, saati belirtilmemiş sınav, bilgilendirme duyurusu, İngilizce duyuru) ölçmek için yazılmış sentetik duyurulardır.

**Neden LLM?** Duyurular sabit bir biçime uymaz, kural tabanlı (regex) bir ayrıştırıcı "önümüzdeki hafta Cuma", "12 Kasım yerine 19 Kasım'a ertelendi" gibi ifadelerde başarısız olur. Bir dil modeli bunları anlayabilir, ancak (a) çıktıyı programın okuyabileceği bir biçimde vermesi, (b) bilmediği şeyi uydurmaması ve (c) kısıtlara uyması için dikkatli prompt tasarımı gerekir. Proje bu üç sorunu ele alır.

---

## 3. Sistem Mimarisi

```
Duyuru metinleri ──► [1] Bilgi çıkarımı ──► JSON (Pydantic ile doğrulanır)
                                               │
                                               ▼
                        [2] Çalışma planı: görev ayrıştır ► takvimle ► Python ile doğrula ► LLM ile düzelt
Duyuru metinleri ──► TF-IDF retriever ──► ilgili 4 parça ──► [3] Soru-cevap (kaynaklı)
```

| Bileşen | Dosya | Görevi |
|---|---|---|
| LLM istemcisi | `src/llm.py` | Gemini'ye OpenAI uyumlu API ile bağlanır; disk önbelleği, dakikada 5 istek sınırı, 429/5xx için yeniden deneme |
| Şemalar | `src/schemas.py` | Çıktı biçimi ve doğrulama (tarih `YYYY-MM-DD`, saat `HH:MM`, tür listesi) |
| Çıkarım | `src/extraction.py` | v1, v2, v3 prompt sürümleri |
| Soru-cevap | `src/rag.py` | Retriever + üç prompt sürümü |
| Planlama | `src/planner.py` | Tek prompt ve prompt zinciri, Python tabanlı kısıt doğrulayıcı |
| Puanlama | `src/scoring.py` | Otomatik değerlendirme ölçütleri |
| Arayüz | `app.py` | Streamlit, 5 sekme (analiz, plan, soru-cevap, test sonuçları, promptlar) |
| Test | `evaluate.py`, `tests/` | Prompt karşılaştırması ve API gerektirmeyen 10 birim testi |

Tüm prompt'lar kodun içine gömülmedi, `prompts/` klasöründe düz metin dosyaları olarak durur. Böylece prompt değişikliği kod değişikliği gerektirmez ve arayüzde "Promptlar" sekmesinden okunabilir.

---

## 4. Model Seçimi

| Konu | Karar | Gerekçe |
|---|---|---|
| Sağlayıcı | Google Gemini, OpenAI uyumlu uç nokta | Ücretsiz katman var; öğrenci projesinde maliyet engeli yok. OpenAI uyumlu API kullanıldığı için `.env` ile başka sağlayıcıya (OpenAI, Groq, Ollama) geçilebilir |
| Test modeli | `gemini-3.5-flash-lite` | Tüm sonuçlar bu modelle üretildi |
| Uygulama varsayılanı | `gemini-3.8-flash` | Kod bu modele ayarlı; `LLM_MODEL` ile değiştirilebilir |
| Sıcaklık | 0 | Aynı girdide aynı çıktı gelsin; testler tekrarlanabilir olsun |

> **Not:** Testlerin başında `gemini-3.8-flash` kullanıldı, ancak Google sunucusu yoğunluk nedeniyle `503` hatası verdi. Bu yüzden `gemini-3.5-flash-lite` ile devam edildi ve **tüm rapor sayıları bu modele aittir**. Daha güçlü bir modelle sonuçların aynı kalacağı varsayılmamalıdır; bu bir sınırlılıktır (Bölüm 11).

---

## 5. Kullanılan Prompt Engineering Teknikleri

| Teknik | Nerede kullanıldı | Neden |
|---|---|---|
| **Zero-shot** | Çıkarım v1, RAG v1 | Karşılaştırma için temel çizgi (baseline) |
| **Role prompting** | Tüm sistem prompt'ları (titiz akademik asistan, güvenilir akademik danışman, takvim planlayıcı) | Modelin hangi titizlikte davranacağını belirlemek |
| **Structured output** | Çıkarım v2/v3; JSON şeması + JSON modu + Pydantic | Çıktıyı programın okuyabilmesi |
| **Few-shot** | Çıkarım v3 (3 çözümlü örnek), RAG v3 (2 örnek cevap) | Beklenen biçimi ve "bilgi yoksa null" davranışını örnekle göstermek |
| **RAG** | Soru-cevap v2/v3 | Modeli duyuru metnine bağlamak, uydurmayı azaltmak |
| **Grounding + atıf** | RAG v3 | Cevabın hangi duyuruya dayandığını göstermek |
| **Prompt chaining** | Çalışma planı | Karmaşık işi küçük adımlara bölmek |
| **Self-correction** | Çıkarım v3, plan zinciri 3. adım | Hata mesajını modele geri vermek |

---

## 6. Prompt Tasarımı ve Sürümleri

### 6.1 Görev 1 — Bilgi çıkarımı

| Sürüm | İçerik |
|---|---|
| **v1** | Sistem prompt'u yok. Tek bir cümle: "şu alanları JSON olarak çıkar". Şema, kural, tarih bağlamı yok |
| **v2** | Rol tanımı, tam JSON şeması, alan bazlı kurallar (tarih biçimi, "uydurma yasak", ertelenen sınavda yeni tarih), duyuru tarihi bağlamı, JSON modu |
| **v3** | v2 + 3 çözümlü örnek (gerçek konuşma geçmişi gibi) + şema doğrulaması başarısız olursa hatayı modele geri gönderen tek turluk düzeltme |

v2'deki kuralların bir kısmı doğrudan test hatalarından çıkarıldı: yıl yazılmamış tarih için "duyuru tarihinden sonra gelen ilk uygun tarih", ertelenmiş sınav için "yeni tarihi yaz", saat için "ofis saatini yazma" gibi.

**Few-shot örneklerinin test setiyle çakışmaması:** v3'teki 3 örnek (Veritabanı ödevi, Bilgisayar Ağları lab sınavı, İşletim Sistemleri bilgilendirmesi) test setindeki 12 duyurunun hiçbiri değildir. Böylece v3'ün başarısı "cevabı ezberleme" ile açıklanamaz.

### 6.2 Görev 2 — Soru-cevap

| Sürüm | İçerik |
|---|---|
| **v1** | Duyuru verilmeden doğrudan soru (bağlamsız zero-shot). RAG'in katkısını ölçmek için temel çizgi |
| **v2** | Basit RAG: retriever'ın getirdiği duyuru parçaları + soru |
| **v3** | Optimize RAG: rol, "yalnızca bağlamı kullan" kuralı, sabit ret cümlesi ("Bu bilgi duyurularda yer almıyor."), zorunlu `[Kaynak: duyuru_kimligi]` atfı, en fazla 3 cümle, bağlamdaki talimatlara uymama kuralı (prompt injection önlemi), 2 örnek cevap |

Retriever TF-IDF (karakter 3-5 n-gram) kullanır. Türkçe ek çeşitliliği (proje/projesi/projeyi) kelime bazlı eşleşmeyi zorlaştırdığı için karakter n-gram tercih edildi.

### 6.3 Görev 3 — Çalışma planı

| Yaklaşım | İçerik |
|---|---|
| **Tek prompt** | Duyurular + günlük saat sınırı verilir, tek istekte plan istenir |
| **Prompt chaining** | (1) Duyurulardan alt görevleri ve tahmini süreleri çıkar → (2) görevleri günlere yerleştir (kesin kısıtlar ve Earliest Deadline First stratejisi sistem prompt'unda) → (3) Python ile doğrula: geçmiş tarih, son tarihten sonra, teslim sabahına iş koyma, günlük saat aşımı, eksik ders → (4) ihlal varsa ihlal listesini modele geri ver ve düzelttir |

Zincirin ayırt edici yanı, adım 3'ün **LLM değil Python** olmasıdır. Kısıt kontrolü deterministiktir, model "kendi planını kontrol ettim" dese bile güvenilmez.

---

## 7. Test Yöntemi

| Görev | Test seti | Ölçütler |
|---|---|---|
| Çıkarım | 12 duyuru × 7 alan = 84 kontrol | Alan doğruluğu, tüm alanları doğru duyuru oranı, JSON geçerliliği, şema geçerliliği, uydurma alan sayısı |
| Soru-cevap | 16 soru (12 cevaplanabilir, 4 duyurularda cevabı olmayan) | Genel doğruluk, doğru ret oranı, halüsinasyon oranı, kaynak doğruluğu, retriever isabeti |
| Plan | 2 senaryo (A: 21 Aralık, günde 6 saat, gerçek 4 duyuru; B: 16 Kasım, günde 4 saat) | Kısıt ihlali sayısı, LLM çağrısı, süre, token |

- **Etiketler elle yazıldı** (beklenen alan değerleri, beklenen kaynak duyuru, "cevaplanabilir / değil" işareti). Puanlama tamamen otomatik, elle düzeltme yapılmadı.
- **Uydurma (halüsinasyon)** tanımı: beklenen değeri `null` olan bir alanı modelin dolu döndürmesi.
- Hepsi `python evaluate.py` ile tekrarlanabilir. Ham model çıktıları `reports/ham_ciktilar/` içinde saklıdır.
- Test tarihi: 21 Aralık 2026, model: `gemini-3.5-flash-lite`, toplam 97 LLM çağrısı.

---

## 8. Sonuçlar

### 8.1 Bilgi çıkarımı

| Ölçüt | v1 Zero-shot | v2 Rol + Şema | v3 + Few-shot + Düzeltme |
|---|---|---|---|
| Alan doğruluğu | %58,3 (49/84) | %97,6 (82/84) | **%98,8 (83/84)** |
| Tüm alanları doğru duyuru | %0 | %83,3 | **%91,7** |
| Geçerli JSON | %100 | %100 | %100 |
| Şemaya uygun çıktı | **%0** | %100 | %100 |
| Uydurulan alan | 2 | 2 | **0** |
| Ort. süre (sn) | 5,02 | 4,90 | 4,66 |
| Ort. token | 563 | 1571 | 2363 |

Alan bazında v1: ders %100, saat %91,7, teslim adresi %75, grup büyüklüğü %83,3, değerlendirme toplamı %50, **tür %0**, **son tarih %8,3**.

![Çıkarım özeti](reports/figures/cikarim_ozet.png)
![Alan bazlı doğruluk](reports/figures/cikarim_alanlar.png)

### 8.2 Soru-cevap (RAG)

Retriever isabeti: **%100** (beklenen duyuru her 16 soruda ilk 4 parça içinde).

| Ölçüt | v1 Bağlamsız | v2 Basit RAG | v3 Optimize RAG |
|---|---|---|---|
| Genel doğruluk | %62,5 | **%100** | **%100** |
| Cevaplanabilir sorularda doğruluk | %58,3 | %100 | %100 |
| Cevapsız soruda doğru ret | %75 | %100 | %100 |
| Halüsinasyon oranı | %25 | %0 | %0 |
| Doğru kaynak gösterme | %0 | %0 | **%100** |
| Ort. süre (sn) | 4,11 | 2,97 | 2,31 |
| Ort. token | 372 | 684 | 1179 |

![RAG özeti](reports/figures/rag_ozet.png)

### 8.3 Çalışma planı

| Senaryo | Yaklaşım | Plan satırı | İhlal (ilk → son) | LLM çağrısı | Süre (sn) | Token |
|---|---|---|---|---|---|---|
| A | Tek prompt | 10 | 1 → 1 | 1 | 8,27 | 2576 |
| A | Prompt zinciri | 11 | **0 → 0** | 6 | 28,23 | 15040 |
| B | Tek prompt | 12 | 2 → 2 | 1 | 9,75 | 1543 |
| B | Prompt zinciri | 11 | **0 → 0** | 5 | 27,67 | 10091 |

![Plan ihlalleri](reports/figures/plan_ihlaller.png)

---

## 9. Prompt Optimizasyonu Analizi

Aşağıdaki tablo, her değişikliğin neyi düzelttiğini ham çıktılara (`reports/ham_ciktilar/`) bakarak gösterir.

### 9.1 Çıkarım: v1 → v2 (en büyük sıçrama: %58 → %98)

v1'in ham çıktıları incelendiğinde sorun "modelin bilgiyi bulamaması" değil, **biçim uyuşmazlığı** çıktı. Model bilgiyi doğru buldu ama programın beklediği biçimde vermedi:

| Alan | v1 çıktısı (örnek) | Beklenen |
|---|---|---|
| `tur` | `"Dönem Projesi"`, `"Final Sınavı"` (serbest metin; 12/12 duyuruda yanlış) | `proje`, `sinav`, `odev`, `diger` |
| `son_tarih` | `"25 Aralık 2026"`, `"23 Kasım Pazartesi"` (yılsız), `"Önümüzdeki hafta Cuma"` (hesaplanmamış) | `2026-12-25` |
| `saat` | `"14.00"` (noktalı) | `14:00` |
| `teslim_adresi` | `"Canvas"` (platform adı) | e-posta / yer; Canvas `teslim_yontemi` alanına gider |
| `grup_buyuklugu_max` | `"Bireysel (1)"` (bir duyuruda metin) | tam sayı |

Bu yüzden v1'in **şema geçerliliği %0**'dır: bir yazılım bu çıktıyı doğrudan kullanamaz. v2'de şemanın açıkça verilmesi, izin verilen değerlerin listelenmesi, biçim kuralları ve duyuru tarihi bağlamı (göreli tarih hesabı için) bu sorunların neredeyse hepsini çözdü. Ders çıkarımı: **structured output için en etkili şey, çıktının tam biçimini ve izin verilen değerleri prompt'ta söylemektir.**

### 9.2 Çıkarım: v2 → v3 (%97,6 → %98,8, uydurma 2 → 0)

v2'nin iki hatası da aynı türdendi: `dd_vize` ve `oi_quiz` duyurularında grup büyüklüğü hiç belirtilmediği halde model bir sayı yazdı (uydurma). v3'teki örneklerde "bilgi yoksa `null`" davranışı çözümlü olarak gösterildi ve bu iki uydurma kayboldu.

> **Dürüst not:** v3'te "öz-düzeltme" mekanizması testte **hiç tetiklenmedi** (0 düzeltme), çünkü v2 ile v3'ün ikisi de %100 şemaya uygun çıktı verdi. Dolayısıyla v2 → v3 farkı **yalnızca few-shot örneklerine** atfedilmelidir; öz-düzeltmenin katkısı bu testle gösterilemedi.

### 9.3 Çıkarım: v3'ün kalan tek hatası

`mp_sunum` duyurusunda "Final projesi sunumları 5.01.2027 Salı…" yazıyor, ama aynı metinde "sunum dosyaları sunumdan **bir gün önce** e-postaya gönderilmelidir" ifadesi de var. v3 `son_tarih` olarak `2027-01-04` döndürdü (dosya gönderme tarihi); beklenen `2027-01-05` idi (sunum günü). Bu bir okuma hatası değil, **"son tarih" tanımının belirsizliğidir**: duyuruda iki geçerli son tarih var. Şemada "ana etkinlik tarihi" ile "ara teslim tarihi" için ayrı alanlar olsaydı bu hata oluşmazdı. Bu, gelecek iş olarak not edilmiştir.

### 9.4 Soru-cevap: v1 → v2 → v3

- **v1 → v2 (%62,5 → %100):** Duyuru metni verilmeyince model, bilmediği şeyleri tahmin etti. Cevaplanabilir 12 sorunun 5'ini (q02, q05, q07, q09, q12) yanlış yanıtladı ve cevabı duyurularda olmayan q16'yı reddetmek yerine cevapladı (halüsinasyon %25). RAG ile bu hataların hepsi gitti.
- **v2 → v3 (kaynak %0 → %100):** Doğruluk zaten %100 idi, v3'ün katkısı **doğrulanabilirliktir**: her cevabın sonunda `[Kaynak: ...]` vardır, öğrenci cevabı duyurudan kontrol edebilir. v2'de model doğru cevap verse de hangi duyuruya dayandığını söylemedi.
- **Token maliyeti:** v3, v2'nin yaklaşık 1,7 katı token kullanır (684 → 1179); ek maliyetin karşılığı atıf ve güvenlik kurallarıdır.

### 9.5 Plan: tek prompt vs zincir

Tek prompt, her iki senaryoda da kısıt ihlali yaptı (A'da teslim günü sabahına iş koyma, B'de son tarihten sonraya görev yerleştirme). Zincirde ihlal sayısı iki senaryoda da **0** oldu. Bedeli: yaklaşık **5-6 kat LLM çağrısı**, **2,8-3,4 kat süre** ve **5,8-6,5 kat token**. Bu ödünleşme kabul edilebilir çünkü hatalı bir takvim, öğrencinin teslimi kaçırmasına neden olabilir; yavaşlık ise bir kez planlama yapılırken tolere edilebilir.

> **Dürüst not:** Zincirin başarısı kısmen **Python doğrulayıcının** katkısıdır. "İlk ihlal = 0" olması, düzeltme turuna gerek kalmadan zincirin ilk planının doğru olduğunu gösterir; yani düzeltme adımı da bu testte kullanılmadı. Zincirin değeri burada özellikle **adımlara bölme** (görev çıkarma ayrı, yerleştirme ayrı) ve **kesin kısıtların ayrı bir sistem prompt'unda yazılması**ndan gelir.

---

## 10. Uygulama (Web Arayüzü)

Streamlit ile yazılan uygulamada beş sekme vardır:

1. **Duyuru analizi:** Duyuru yapıştırılır veya hazır örnek seçilir; v1/v2/v3 yan yana karşılaştırılabilir. Çıktı tablo ve JSON olarak görünür.
2. **Çalışma planı:** Günlük saat sınırı ve bugünün tarihi girilir; plan ve kural ihlali sayısı gösterilir. Tek prompt ile zincir karşılaştırılabilir.
3. **Soru-cevap:** Sohbet arayüzü; cevaplar kaynakla birlikte gelir, bilgi yoksa "Bu bilgi duyurularda yer almıyor." denir.
4. **Test sonuçları:** Bu rapordaki tablolar ve grafikler.
5. **Promptlar:** Tüm prompt dosyalarının içeriği.

API anahtarı `.env` dosyasından veya kenar çubuğundan alınır; anahtar GitHub'a yüklenmez (`.gitignore`).

---

## 11. Sınırlılıklar

- **Küçük test setleri.** 12 duyuru, 16 soru ve 2 plan senaryosu istatistiksel iddia için küçüktür. %100 sonuçlar "bu test setinde hata yok" demektir, "her durumda %100" demek değildir. Tek bir duyurunun hatası çıkarım doğruluğunu yaklaşık 8 puan oynatır.
- **Tek model.** Tüm sonuçlar `gemini-3.5-flash-lite` içindir. Başka modeller farklı sonuç verebilir.
- **Test setini ve prompt'ları aynı kişi yazdı.** Few-shot örnekleri test setinden ayrı tutuldu, ancak v2 kurallarının bir kısmı test hatalarına bakılarak yazıldı; bu, v2/v3 sonuçlarını bir miktar iyimser yapmış olabilir.
- **Test duyurularının çoğu kısa ve temiz.** Gerçek hayatta taranmış PDF, tablo, görsel içeren duyurular bu projenin kapsamı dışındadır.
- **Öz-düzeltme ve düzeltme turu test edilmedi.** İkisi de testte hiç tetiklenmedi (Bölüm 9.2, 9.5). Mekanizmalar çalışır durumdadır (birim testleri ve MockLLM ile doğrulandı) ancak katkıları ölçülmemiştir.
- **Retriever basit.** 12 duyuruluk küçük bir derlemede TF-IDF yeterli oldu (%100 isabet); binlerce duyuruda gömme (embedding) tabanlı arama gerekebilir.
- **Ücretsiz katman:** Dakikada 5 istek sınırı yüzünden tam testler ~14 dakika sürer.

---

## 12. Sonuç ve Gelecek Çalışmalar

Bu projede aynı LLM, yalnızca prompt'ları değiştirilerek **%58'den %99'a** ulaştı ve ölçüm gösterdi ki bunun büyük kısmı model gücünden değil **çıktı biçiminin ve kuralların açıkça tanımlanmasından** geldi. Soru-cevapta asıl kazanç doğruluktan çok **güvenilirlik** (uydurmamak, kaynak göstermek) oldu. Planlamada ise kısıtların deterministik biçimde Python'da doğrulanması, LLM'in "kontrol ettim" demesinden çok daha güvenilir çıktı.

Gelecek çalışmalar:
1. Şemaya "ana etkinlik tarihi" ve "ara teslim tarihi" için ayrı alanlar eklemek (Bölüm 9.3).
2. Daha büyük ve daha çeşitli test setleri; birden fazla modelde tekrar.
3. Self-correction'ın katkısını ölçmek için kasıtlı bozuk çıktı üreten zor örnekler eklemek.
4. Gömme tabanlı retriever ve PDF duyuru desteği.
5. Takvimin Google Calendar'a aktarılması.

---

## 13. Kullanılan Araçlar ve Beyan

Proje, dersin duyurusunda izin verildiği şekilde yapay zekâ destekli geliştirme (vibe coding) ile hazırlanmıştır. Kod ve prompt'lar yazılırken bir yapay zekâ asistanından yararlanılmış; tasarım kararları, test sonuçlarının yorumlanması ve projenin çalıştırılması öğrenci tarafından yapılmıştır. Uygulamanın LLM'i Google Gemini'dir. Kullanılan ana kütüphaneler: `openai` (istemci), `pydantic`, `scikit-learn` (TF-IDF), `streamlit`, `pandas`, `matplotlib`, `pytest`.

**Çalıştırma:** `README.md` dosyasındaki adımlara bakınız.
