# Deneysel Sonuçlar ve Başarı Metrikleri Raporu

Bu değerlendirme, **36 adet** etiketli APA/IEEE kaynakça örneği üzerinde 12 küresel akademik veri tabanı kullanılarak gerçekleştirilmiştir.

## 1. İkili Sınıflandırma Metrikleri (Sorunlu / Uydurma Kaynak Tespiti)

| Metrik | Değer |
| :--- | ---: |
| **Accuracy (Doğruluk)** | **%94.44** |
| **Precision (Kesinlik)** | **%95.83** |
| **Recall (Duyarlılık)** | **%95.83** |
| **F1-Score** | **%95.83** |
| 4-Sınıflı Tam Kategori Doğruluğu | %94.44 |

**Karmaşıklık Matrisi (Confusion Matrix):** TP=23, TN=11, FP=1, FN=1

## 2. Kategori Bazlı Doğruluk Tablosu

| Kategori | Test Sayısı | Doğru Tespit | Başarı Oranı |
| :--- | ---: | ---: | ---: |
| Gerçek & Doğru Kaynak (`VALID`) | 12 | 11 | %91.7 |
| Hatalı Metadata (`MISMATCH`) | 10 | 9 | %90.0 |
| Kırık DOI Kurtarma (`INVALID_DOI`) | 4 | 4 | %100.0 |
| Uydurma / Halüsinasyon (`FAKE`) | 10 | 10 | %100.0 |

## 3. Performans ve Süre Ölçümleri

| Ölçüm | Değer |
| :--- | ---: |
| Toplam Tarama Süresi (Soğuk / 36 Kaynak) | 43.19 sn |
| Toplam Tarama Süresi (Önbellekli / 36 Kaynak) | 6.955 sn |
| Önbellek Hızlanma Çarpanı | 6.2x |
| Kaynak Başına Ortalama Süre | 12.65 sn |
| Kaynak Başına Medyan Süre | 1.52 sn |
