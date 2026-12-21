# Test Sonuçları

- **Model:** `gemini-3.5-flash-lite`  
- **Tarih:** 2026-12-21 14:32  
- **Toplam LLM çağrısı:** 97 (önbellekten gelenler dahil)  

> Bu dosya `python evaluate.py` tarafından otomatik üretilmiştir. Modelin her vaka için ürettiği ham çıktılar `reports/ham_ciktilar/` klasöründedir.

## 1. Bilgi çıkarımı (12 duyuru × 7 alan)

| Metrik | v1: Zero-shot (temel) | v2: Role + Structured Output | v3: Role + Structured Output + Few-shot + Self-correction |
|---|---|---|---|
| Alan doğruluğu | %58.3 | %97.6 | %98.8 |
| Tüm alanları doğru duyuru | %0.0 | %83.3 | %91.7 |
| Geçerli JSON | %100.0 | %100.0 | %100.0 |
| Şemaya uygun çıktı | %0.0 | %100.0 | %100.0 |
| Uydurulan alan sayısı (halüsinasyon) | 2 | 2 | 0 |
| Öz-düzeltme tetiklenen vaka | 0 | 0 | 0 |
| Ort. süre (sn) | 5.02 | 4.9 | 4.66 |
| Ort. token | 563 | 1571 | 2363 |

**Alan bazında doğruluk**

| Alan | v1 | v2 | v3 |
|---|---|---|---|
| Ders adı | %100.0 | %100.0 | %100.0 |
| Tür | %0.0 | %100.0 | %100.0 |
| Son tarih | %8.3 | %100.0 | %91.7 |
| Saat | %91.7 | %100.0 | %100.0 |
| Teslim adresi | %75.0 | %100.0 | %100.0 |
| Grup büyüklüğü | %83.3 | %83.3 | %100.0 |
| Puanlama toplamı | %50.0 | %100.0 | %100.0 |

![](figures/cikarim_ozet.png)

![](figures/cikarim_alanlar.png)

**Hatalı alanlar (vaka bazında)**

| Vaka | v1 | v2 | v3 |
|---|---|---|---|
| ml_proje | ❌ Tür, Son tarih, Puanlama toplamı | ✅ | ✅ |
| pe_proje | ❌ Tür, Son tarih, Puanlama toplamı | ✅ | ✅ |
| ml_final | ❌ Tür, Son tarih, Grup büyüklüğü | ✅ | ✅ |
| pe_final | ❌ Tür, Son tarih, Grup büyüklüğü | ✅ | ✅ |
| vy_odev3 | ❌ Tür, Son tarih, Teslim adresi, Puanlama toplamı | ✅ | ✅ |
| dd_vize | ❌ Tür, Son tarih, Teslim adresi | ❌ Grup büyüklüğü | ✅ |
| bm_notlar | ❌ Tür | ✅ | ✅ |
| oi_quiz | ❌ Tür, Son tarih | ❌ Grup büyüklüğü | ✅ |
| se_lab4 | ❌ Tür, Son tarih, Saat, Puanlama toplamı | ✅ | ✅ |
| mp_sunum | ❌ Tür, Son tarih, Puanlama toplamı | ✅ | ❌ Son tarih |
| lc_odev5 | ❌ Tür, Son tarih | ✅ | ✅ |
| yze_makale | ❌ Tür, Son tarih, Teslim adresi, Puanlama toplamı | ✅ | ✅ |

## 2. Soru-cevap / RAG (16 soru)

Retriever başarımı (beklenen duyuru ilk 4 parçada): **%100.0** (20 parça)

| Metrik | v1: Bağlamsız zero-shot (RAG yok) | v2: Temel RAG | v3: Optimize RAG (Role + Grounding + Few-shot + Kaynak) |
|---|---|---|---|
| Genel doğruluk | %62.5 | %100.0 | %100.0 |
| Cevaplanabilir sorularda doğruluk | %58.3 | %100.0 | %100.0 |
| Cevaplanamaz sorularda doğru ret | %75.0 | %100.0 | %100.0 |
| Halüsinasyon oranı (cevaplanamaz sorular) | %25.0 | %0.0 | %0.0 |
| Doğru kaynak gösterme | %0.0 | %0.0 | %100.0 |
| Ort. süre (sn) | 4.11 | 2.97 | 2.31 |
| Ort. token | 372 | 684 | 1179 |

![](figures/rag_ozet.png)

**Vaka bazında sonuçlar**

| Soru | v1 | v2 | v3 |
|---|---|---|---|
| Prompt Engineering dönem projesi en fazla kaç kişilik gruplarla yapılabilir? | ✅ | ✅ | ✅ |
| Machine Learning projesinin son teslim tarihi ve saati nedir? | ❌ | ✅ | ✅ |
| ML projesinde web uygulaması ve kullanıcı arayüzü kaç puan değerinde? | ✅ | ✅ | ✅ |
| Proje teslim e-postasına dosya eki ekleyebilir miyim? | ✅ | ✅ | ✅ |
| Prompt Engineering final sınavında ne tür sorular sorulacak? | ❌ | ✅ | ✅ |
| Machine Learning final sınavında öğrencinin projesine özel sorular sorulacak mı? | ✅ | ✅ | ✅ |
| Diferansiyel Denklemler vizesi hangi tarihe ve saate ertelendi? | ❌ | ✅ | ✅ |
| Veri Yapıları 3. ödevini kaç kişilik grupla yapabilirim? | ✅ | ✅ | ✅ |
| Software Engineering lab raporunu geç teslim edersem ceza nedir? | ❌ | ✅ | ✅ |
| Lineer Cebir 5. ödevini nereye teslim etmeliyim? | ✅ | ✅ | ✅ |
| Olasılık kısa sınavında hesap makinesi kullanabilir miyim? | ✅ | ✅ | ✅ |
| Mobil Programlama sunum dosyalarını ne zaman ve nereye göndermeliyiz? | ❌ | ✅ | ✅ |
| Machine Learning final sınavı hangi salonda yapılacak? *(cevaplanamaz)* | ✅ | ✅ | ✅ |
| Prompt Engineering projesini geç teslim edersem kaç puan kesilir? *(cevaplanamaz)* | ✅ | ✅ | ✅ |
| Bilgisayar Mimarisi vize sınavı ne zaman yapılacak? *(cevaplanamaz)* | ✅ | ✅ | ✅ |
| Lineer Cebir 5. ödevi kaç puan değerinde? *(cevaplanamaz)* | ❌ | ✅ | ✅ |

## 3. Çalışma planı (Prompt Chaining)

| Senaryo | Yaklaşım | Geçerli JSON | Plan satırı | İhlal (ilk) | İhlal (son) | LLM çağrısı | Süre (sn) | Token |
|---|---|---|---|---|---|---|---|---|
| senaryo_a | Tek prompt | ✅ | 10 | 1 | 1 | 1 | 8.27 | 2576 |
| senaryo_a | Prompt Chaining (4 adım + doğrulama) | ✅ | 11 | 0 | 0 | 6 | 28.23 | 15040 |
| senaryo_b | Tek prompt | ✅ | 12 | 2 | 2 | 1 | 9.75 | 1543 |
| senaryo_b | Prompt Chaining (4 adım + doğrulama) | ✅ | 11 | 0 | 0 | 5 | 27.67 | 10091 |

![](figures/plan_ihlaller.png)

**senaryo_a – tek – ilk plandaki ihlaller:**

- 2026-12-30 – Prompt Engineering: teslim/sınav günü sabah 09:00, o güne görev konmamalı

**senaryo_b – tek – ilk plandaki ihlaller:**

- 2026-11-19 – Diferansiyel Denklemler: teslim/sınav günü sabah 10:30, o güne görev konmamalı
- 2026-11-21 – Veri Yapıları: görev son tarihten (2026-11-20) sonra

