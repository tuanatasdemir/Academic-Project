# Akademik Kaynakça Doğrulama, Metin İçi Atıf Tutarlılığı ve Çoklu Veri Tabanı Tarama Sistemi

> **Lisans Bitirme Projesi**  
> **Üniversite / Bölüm:** Tekirdağ Namık Kemal Üniversitesi — Bilgisayar Mühendisliği  
> **Geliştirici:** Nimet Tuana Taşdemir  
> **Danışman:** Rabia Korkmaz Tan  
> **Akademik Yıl:** 2026–2027  
> **Sürüm:** 2.1.0  
> **Canlı Uygulama:** [https://academic-project-zdy2.onrender.com](https://www.google.com/search?q=https://academic-project-zdy2.onrender.com)

## 1. Özet

Bu proje, akademik metinlerdeki (`.docx` ve `.pdf`) kaynakça kayıtlarının doğruluğunu ve metin içi atıflarla olan tutarlılığını otomatik olarak denetleyen; tekil APA/IEEE künyelerinde uydurma (halüsinasyon) kaynak tespiti yapabilen ve makale başlığı/yazar bilgisiyle **12 küresel akademik veri tabanında** doğrudan tarama ile tek tıkla kaynakça analizi sunan web tabanlı bir doğrulama sistemidir.

Sistem; numaralı (`[1]`) ve APA (`(Yazar, Yıl)`) atıf biçimlerini ayrıştırır, metin içi atıf–kaynakça eşleşmelerini kontrol eder ve her bir kaynağı DOI, başlık benzerliği, yazar soyadı, yayın yılı ve sayfa aralığı ölçütleri üzerinden asenkron olarak doğrular. Böylece hatalı/kırık DOI'ler, yazar veya yıl tutarsızlıkları ve üretken yapay zekâ kaynaklı var olmayan referanslar yüksek doğrulukla tespit edilir.

## 2. Projenin Amacı ve Çözdüğü Problemler

Akademik tez, makale ve bildirilerin hazırlanma sürecinde sık karşılaşılan şu sorunların otomatik denetimi hedeflenmiştir:

- **Metin içi atıf ve kaynakça uyumsuzlukları:** Metinde atıf yapıldığı hâlde kaynakçada yer almayan eserler, kaynakçada bulunup metinde hiç kullanılmayan referanslar ve mükerrer (tekrar eden) kayıtlar.
- **Metadata hataları:** Yazar soyadı, yayın yılı, başlık veya sayfa numarası uyuşmazlıkları.
- **Yapay zekâ halüsinasyonu ve uydurma kaynaklar:** Tekil bir APA/IEEE künyesinin gerçek, hatalı veya tamamen uydurma olup olmadığının alan bazlı karşılaştırmayla doğrulanması.
- **Geçersiz veya sahte DOI kayıtları:** Hatalı yazılmış DOI'lerin tespiti ve eserin başlık/yazar üzerinden gerçek DOI'sinin kurtarılması.
- **DOI'siz ve çok dilli yayınların doğrulanması:** Hem Türkçe hem İngilizce hakemli dergi, konferans bildirisi, kitap ve önbasım (preprint) yayınlarının 12 küresel akademik dizinde eşzamanlı sorgulanması.
- **Hızlı literatür taraması ve kaynakça inceleme:** Dosya yüklemeye gerek kalmadan makale adı ve opsiyonel yazar bilgisiyle arama yapma ve bulunan makalenin kaynakçasını tek tıkla analiz etme.

## 3. Sistem Özellikleri

- **Çoklu Belge Formatı Desteği (`.docx` ve `.pdf`):**
  - Word belgelerinde paragrafların yanı sıra tablo hücrelerindeki atıflar da belge sırası korunarak okunur (`python-docx`).
  - PDF belgelerinde çift sütunlu (IEEE/ACM) düzenler okuma sırasına göre ayrıştırılır; sayfa üst/alt bilgisi, tekil sayfa numaraları, satır sonu tirelemeleri ve Unicode ligatürleri temizlenir (`PyMuPDF / fitz`, `fitz.TEXTFLAGS_TEXT` hızlı metin bayrağı ile).
- **Metin İçi Atıf Tutarlılığı Analizi:**
  - Numaralı (`[1]`) ve APA (`(Yazar, Yıl)`) atıf yakalama.
  - Kaynakçada eksik olanlar, metinde hiç kullanılmayanlar, mükerrer kayıtlar ve metin içi yazar/yıl uyuşmazlıkları raporlama.
  - Atıf yapılan cümleler ile makale başlığı/özeti arasındaki kavramsal bağlam kontrolü.
- **Tekil APA / IEEE Künye Doğrulama ve Halüsinasyon Tespiti:**
  - Kullanıcı tarafından yapıştırılan tek bir künyeyi ayrıştırır, 12 veri tabanında sorgular ve **Gerçek / Hatalı / Uydurma** kararıyla birlikte beklenen–bulunan alan farklarını satır bazında gösterir (`POST /verify-citation`).
- **İsimle Makale Arama ve Tek Tıkla Kaynakça Analizi:**
  - Dosya yüklemeden başlık ve opsiyonel yazar soyadı ile arama yapılabilir (`GET /search`); sonuçlar benzerlik oranına göre sıralanır ve tekrarlar temizlenir.
  - Arama sonuçlarında listelenen makalelerin referans listesi tek tıkla çekilip doğrulanabilir (`GET /analyze-article`).
- **12 Küresel Akademik Veri Tabanı Entegrasyonu:**
  - **Katman 1 (Toplu Ön Yükleme ve Doğrudan DOI Doğrulama):** OpenAlex üzerinde 50'li toplu DOI ön yüklemesi (`prefetch_dois_batch`) ve 2 aşamalı paralel DOI doğrulama (Crossref, DataCite, OpenAlex, Europe PMC).
  - **Katman 2 (Çok Aşamalı Başlık + Yazar + Yıl Taraması):** İlk aşamada **Crossref, OpenAlex, DBLP ve Europe PMC**; güçlü eşleşme bulunamadığında ikinci aşamada **Semantic Scholar, arXiv, DOAJ, Open Library, PubMed, OpenAIRE ve HAL** devreye alınır.
  - **Katman 3 (Web / Dokümantasyon Sınıflandırması):** DOI içermeyen ancak geçerli erişim adresi (URL) barındıran yazılım ve teknik dokümantasyon kaynakları ayrı sınıflandırılır.
- **Esnek Metin Benzerliği ve Güven Skoru:**
  - Türkçe karakter ve noktalama normalizasyonu sonrası `RapidFuzz` (`TheFuzz` ve standart `difflib` yedekli) ile başlık benzerliği hesaplanır.
  - Güven skoru ağırlıklı olarak hesaplanır: `%55 Başlık Benzerliği + %30 Yazar Uyumu + %15 Yıl Uyumu` (±1 yıl Online First toleransı ile).
- **Kayıpsız Performans ve Dayanıklılık Optimizasyonları:**
  - Ortak `httpx.AsyncClient` bağlantı havuzu (`keep-alive`), OpenAlex 50'li toplu DOI ön yükleme, `asyncio.Semaphore(10)` eşzamanlılık kontrolü, bloklayıcı PDF/DOCX okuma işlemlerinin `asyncio.to_thread` ile arka plan iş parçacıklarına alınması, bellek içi önbellek (`METADATA_CACHE`) ve HTTP 429/ağ hatalarına karşı üstel geri çekilme (`Exponential Backoff`).

## 4. Sistem Mimarisi ve Dizin Yapısı

```text
Academic-Project/
├── main.py                          # FastAPI uygulaması, PDF/DOCX okuma ve tüm API uç noktaları
├── index.html                       # Tailwind CSS tabanlı tek sayfalık web arayüzü
├── requirements.txt                 # Python bağımlılık listesi
├── README.md                        # Proje dokümantasyonu
├── .gitignore                       # Git tarafından hariç tutulan dosyalar
├── app/
│   ├── parsers/
│   │   └── citation_regex.py        # Paragraf/PDF çıkarıcı, bölüm ayrıştırıcı, numaralı ve APA atıf denetleyici
│   └── services/
│       ├── crossref_service.py      # 12 veri tabanlı ana doğrulama, benzerlik motoru ve arama servisi
│       ├── arxiv_service.py         # arXiv Atom XML ayrıştırıcı ve arama modülü
│       ├── dblp_service.py          # DBLP Computer Science API modülü
│       └── europepmc_service.py     # Europe PMC REST API modülü
└── tests/
    ├── test_citation_verifier.py    # Çevrimdışı pytest birim testleri (10 test)
    ├── benchmark_metrics.py         # 36 senaryoluk gerçek API benchmark ve metrik ölçüm betiği
    ├── benchmark_results.csv        # Benchmark ham sonuç tablosu
    ├── benchmark_results.json       # Benchmark JSON çıktısı
    ├── benchmark_summary.md         # Benchmark özet raporu
    ├── plot_benchmark_charts.py     # seaborn + scikit-learn tabanlı 300 DPI kurumsal grafik üretici
    ├── fig_confusion_matrix.png     # Karmaşıklık matrisi grafiği
    └── fig_category_accuracy.png    # Kategori bazlı başarı grafiği
```

## 5. Kullanılan Teknolojiler ve Veri Kaynakları

| Katman / Alan | Teknoloji / Servis | Kullanım Amacı |
| :--- | :--- | :--- |
| Backend Çatısı | FastAPI, Uvicorn | Asenkron REST API ve statik arayüz sunumu |
| Belge İşleme | `python-docx`, `PyMuPDF (fitz)` | `.docx` ve `.pdf` metin/tablo ayrıştırma |
| Benzerlik Motoru | `rapidfuzz`, `thefuzz`, `python-Levenshtein` | Başlık ve yazar bulanık metin eşleştirme |
| HTTP İstemcisi | `httpx` (Ortak `AsyncClient`) | Harici akademik API'lere paralel, havuzlu ve yeniden denemeli istekler |
| Frontend Arayüzü | HTML5, Tailwind CSS (CDN), Vanilla JavaScript | Dosya yükleme, tekil künye doğrulama, arama ve sonuç görselleştirme |
| Test ve Görselleştirme | `pytest`, `scikit-learn`, `seaborn`, `matplotlib` | Birim testleri, benchmark metrikleri ve 300 DPI sunum grafikleri |
| Akademik Veri Tabanları (12) | Crossref, OpenAlex, DBLP, Europe PMC, arXiv, DataCite, Semantic Scholar, DOAJ, Open Library, PubMed, OpenAIRE, HAL | Çoklu kaynaklı, Türkçe ve İngilizce bibliyografik doğrulama ve tarama |

## 6. Kurulum ve Çalıştırma

### Gereksinimler

- Python 3.10 veya üzeri
- `pip` paket yöneticisi

### Yerel Kurulum Adımları

1. Depoyu bilgisayarınıza klonlayın ve proje klasörüne girin:
   ```bash
   git clone https://github.com/tuanatasdemir/Academic-Project.git
   cd Academic-Project
   ```

2. (Önerilen) Sanal ortam oluşturun ve aktif edin:
   ```bash
   python -m venv venv
   ```
   - **Windows (CMD):**
     ```cmd
     venv\Scripts\activate
     ```
   - **macOS / Linux:**
     ```bash
     source venv/bin/activate
     ```

3. Bağımlılıkları kurun:
   ```bash
   python -m pip install -r requirements.txt
   ```

4. FastAPI sunucusunu başlatın:
   ```bash
   python -m uvicorn main:app --reload
   ```

5. Tarayıcınızdan uygulamaya erişin:
   - **Web Arayüzü:** `http://127.0.0.1:8000`
   - **Etkileşimli API Dokümantasyonu (Swagger UI):** `http://127.0.0.1:8000/docs`

### Testleri ve Benchmark Grafiklerini Çalıştırma

```bash
# Çevrimdışı birim testleri
python -m pytest tests/test_citation_verifier.py -v

# 36 senaryoluk gerçek API benchmark değerlendirmesi
python tests/benchmark_metrics.py

# 300 DPI karmaşıklık matrisi ve kategori başarı grafiklerini üretme
python tests/plot_benchmark_charts.py
```

## 7. API Uç Noktaları (Endpoints)

| Metot | Uç Nokta | Açıklama | Temel Parametreler |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Web arayüzünü (`index.html`) sunar. | — |
| `GET` | `/status` | Sistem durumunu, sürümü ve desteklenen veri tabanlarını döndürür. | — |
| `POST` | `/analyze` | Yüklenen `.docx` veya `.pdf` belgesindeki atıf ve kaynakçaları denetler. | `file` (multipart), `similarity_threshold` (50–100, varsayılan: 80) |
| `POST` | `/verify-citation` | Tekil APA veya IEEE künyesini doğrular; uydurma/hatalı kararını ve alan farklarını döndürür. | `citation` (JSON gövdesi), `similarity_threshold` (opsiyonel) |
| `GET` | `/search` | Makale başlığı ve opsiyonel yazar/yıl bilgisiyle akademik veri tabanlarında arama yapar. | `query` (en az 6 karakter), `author` (opsiyonel), `year` (opsiyonel) |
| `GET` | `/analyze-article` | Bulunan bir makalenin açık erişimli kaynakçasını tek tıkla çekip doğrular. | `doi` veya `title`, `similarity_threshold` (opsiyonel) |

### Örnek `/search` İsteği

```http
GET /search?query=Attention+Is+All+You+Need&author=Vaswani
```

## 8. Doğrulama Durum Kodları

| Durum Kodu | Anlamı |
| :--- | :--- |
| `VERIFIED` | DOI üzerinden tam doğrulama başarılı; başlık, yazar ve yıl bilgileri uyumlu. |
| `VERIFIED_BY_TITLE_AUTHOR` | Belgede DOI yer almıyor ancak eser başlık, yazar ve yıl üzerinden doğrulandı. |
| `WEB_OR_DOCUMENTATION_SOURCE` | Akademik DOI yerine erişim adresi içeren web veya yazılım dokümantasyonu kaynağı. |
| `METADATA_MISMATCH` | Başlık eşleşti ancak yazar, yıl veya sayfa bilgisinde uyuşmazlık tespit edildi. |
| `TITLE_MISMATCH_WARNING` | Eser bulundu ancak başlık benzerliği belirlenen eşik değerin altında kaldı. |
| `INVALID_DOI_BUT_PAPER_EXISTS` | Belgedeki DOI geçersiz ancak eser başlık ve yazar taramasıyla bulundu. |
| `FAKE_OR_NOT_FOUND` | Yazılan DOI hiçbir dizinde bulunamadı ve başlık/yazar taraması sonuçsuz kaldı. |
| `UNVERIFIED_NO_MATCH` | DOI'siz kayıt için 12 akademik veri tabanında eşleşen hakemli yayın bulunamadı. |

## 9. Deneysel Sonuçlar ve Performans Değerlendirmesi

Sistemin gerçek dünya başarımı, 12 gerçek/doğru kaynak, 10 kasıtlı metadata hatalı kaynak, 4 kırık DOI'li kaynak ve 10 uydurma (halüsinasyon) kaynaktan oluşan **36 etiketli APA/IEEE künyesi** üzerinde canlı API sorgularıyla ölçülmüştür (`tests/benchmark_results.csv`).

### İkili Sorun Tespiti Metrikleri (Geçerli vs. Hatalı/Uydurma)

| Metrik | Sonuç |
| :--- | :--- |
| **Doğruluk (Accuracy)** | **%94.44** (34 / 36) |
| **Kesinlik (Precision)** | **%95.83** (23 / 24) |
| **Duyarlılık (Recall)** | **%95.83** (23 / 24) |
| **F1-Skoru** | **%95.83** |
| **Karmaşıklık Matrisi** | `TP = 23`, `TN = 11`, `FP = 1`, `FN = 1` |

### Kategori Bazlı Tam Eşleşme Başarısı

| Test Kategorisi | Doğru / Toplam | Başarı Oranı |
| :--- | :---: | :---: |
| Uydurma / Halüsinasyon Kaynak (`FAKE`) | 10 / 10 | **%100.0** |
| Kırık DOI Tespiti ve Kurtarma (`INVALID_DOI`) | 4 / 4 | **%100.0** |
| Gerçek ve Doğru Kaynak (`VALID`) | 11 / 12 | **%91.7** |
| Hatalı Metadata (`MISMATCH`) | 9 / 10 | **%90.0** |





## 10. Bilinen Sınırlamalar

- Yalnızca metin katmanı içeren PDF dosyaları doğrudan okunabilir; taranmış görüntü (OCR'sız) PDF belgelerinden metin çıkarılamaz.
- Harici akademik API'lerin hız limitleri (rate limit) yoğun sorgularda yanıt süresini uzatabilir.
- Bellek içi önbellek (`METADATA_CACHE`) uygulama yeniden başlatıldığında sıfırlanır.

## 11. Lisans

Bu proje akademik eğitim ve lisans bitirme tezi kapsamında geliştirilmiştir.
