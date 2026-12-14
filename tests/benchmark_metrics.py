"""
Lisans Bitirme Tezi ve Proje Afişi İçin Otomatik Benchmark & Başarı Metrikleri Scripti
------------------------------------------------------------------------------------
36 adet etiketli (ground-truth) akademik künye üzerinden sistemin:
  - Accuracy (Doğruluk), Precision (Kesinlik), Recall (Duyarlılık), F1-Skoru
  - Kategori bazlı başarı oranları (VALID, MISMATCH, INVALID_DOI, FAKE)
  - Ortalama / Medyan / Toplam sorgu süreleri ve önbellek (cache) hızlanması
metriklerini hesaplar ve CSV, JSON ile teze doğrudan eklenebilir Markdown raporu üretir.

Çalıştırma (Proje ana klasöründen):
    python tests/benchmark_metrics.py
"""

import asyncio
import csv
import json
import os
import statistics
import sys
import time
from typing import Any

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.parsers.citation_regex import parse_bibliography_line
from app.services.crossref_service import (
    METADATA_CACHE,
    prefetch_dois_batch,
    verify_reference_with_crossref,
)


# ---------------------------------------------------------------------------
# 36 ÖRNEKLİK ETİKETLİ (GROUND-TRUTH) TEST SETİ
# Kategoriler:
#   VALID       -> Gerçek ve doğru künye (Beklenen: VERIFIED / VERIFIED_BY_TITLE_AUTHOR)
#   MISMATCH    -> Eser gerçek ancak yazar/yıl/sayfa hatalı (Beklenen: METADATA_MISMATCH / TITLE_MISMATCH_WARNING)
#   INVALID_DOI -> Eser gerçek ancak DOI numarası bozuk/yanlış (Beklenen: INVALID_DOI_BUT_PAPER_EXISTS)
#   FAKE        -> Tamamen uydurma / yapay zekâ halüsinasyonu (Beklenen: FAKE_OR_NOT_FOUND / UNVERIFIED_NO_MATCH)
# ---------------------------------------------------------------------------

BENCHMARK_DATASET: list[dict[str, str]] = [
    # --- 1. GERÇEK VE DOĞRU KAYNAKLAR (12 Örnek: APA + IEEE, DOI'li + DOI'siz, EN + TR) ---
    {
        "id": "V01",
        "category": "VALID",
        "format": "IEEE",
        "citation": '[1] K. He, X. Zhang, S. Ren, and J. Sun, "Deep Residual Learning for Image Recognition," IEEE CVPR, pp. 770-778, 2016. doi: 10.1109/CVPR.2016.90',
    },
    {
        "id": "V02",
        "category": "VALID",
        "format": "APA",
        "citation": "LeCun, Y., Bengio, Y., & Hinton, G. (2015). Deep learning. Nature, 521(7553), 436-444. https://doi.org/10.1038/nature14539",
    },
    {
        "id": "V03",
        "category": "VALID",
        "format": "IEEE",
        "citation": '[3] A. Vaswani et al., "Attention Is All You Need," Advances in Neural Information Processing Systems (NeurIPS), 2017.',
    },
    {
        "id": "V04",
        "category": "VALID",
        "format": "APA",
        "citation": "Devlin, J., Chang, M. W., Lee, K., & Toutanova, K. (2019). BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding. NAACL-HLT.",
    },
    {
        "id": "V05",
        "category": "VALID",
        "format": "APA",
        "citation": "Breiman, L. (2001). Random Forests. Machine Learning, 45(1), 5-32. https://doi.org/10.1023/A:1010933404324",
    },
    {
        "id": "V06",
        "category": "VALID",
        "format": "IEEE",
        "citation": '[6] S. Hochreiter and J. Schmidhuber, "Long Short-Term Memory," Neural Computation, vol. 9, no. 8, pp. 1735-1780, 1997. doi: 10.1162/neco.1997.9.8.1735',
    },
    {
        "id": "V07",
        "category": "VALID",
        "format": "APA",
        "citation": "Cortes, C., & Vapnik, V. (1995). Support-vector networks. Machine Learning, 20(3), 273-297. https://doi.org/10.1007/BF00994018",
    },
    {
        "id": "V08",
        "category": "VALID",
        "format": "IEEE",
        "citation": '[8] I. Goodfellow et al., "Generative Adversarial Nets," Advances in Neural Information Processing Systems, 2014.',
    },
    {
        "id": "V09",
        "category": "VALID",
        "format": "APA",
        "citation": "Silver, D., Huang, A., Maddison, C. J., et al. (2016). Mastering the game of Go with deep neural networks and tree search. Nature, 529, 484-489. https://doi.org/10.1038/nature16961",
    },
    {
        "id": "V10",
        "category": "VALID",
        "format": "IEEE",
        "citation": '[10] J. Dean and S. Ghemawat, "MapReduce: Simplified Data Processing on Large Clusters," Communications of the ACM, vol. 51, no. 1, pp. 107-113, 2008. doi: 10.1145/1327452.1327492',
    },
    {
        "id": "V11",
        "category": "VALID",
        "format": "APA",
        "citation": "Krizhevsky, A., Sutskever, I., & Hinton, G. E. (2017). ImageNet classification with deep convolutional neural networks. Communications of the ACM, 60(6), 84-90. https://doi.org/10.1145/3065386",
    },
    {
        "id": "V12",
        "category": "VALID",
        "format": "APA",
        "citation": "Kingma, D. P., & Ba, J. (2015). Adam: A Method for Stochastic Optimization. ICLR.",
    },

    # --- 2. BİLİNÇLİ HATALI METADATA (10 Örnek: Yanlış Yazar / Yanlış Yıl / Yanlış Sayfa) ---
    {
        "id": "M01",
        "category": "MISMATCH",
        "format": "APA",
        "citation": "Yilmaz, A., & Demir, B. (2016). Deep Residual Learning for Image Recognition. IEEE CVPR, 770-778. https://doi.org/10.1109/CVPR.2016.90",
    },
    {
        "id": "M02",
        "category": "MISMATCH",
        "format": "APA",
        "citation": "LeCun, Y., Bengio, Y., & Hinton, G. (2022). Deep learning. Nature, 521(7553), 436-444. https://doi.org/10.1038/nature14539",
    },
    {
        "id": "M03",
        "category": "MISMATCH",
        "format": "IEEE",
        "citation": '[15] M. Kaya and E. Can, "Attention Is All You Need," NeurIPS, 2017.',
    },
    {
        "id": "M04",
        "category": "MISMATCH",
        "format": "APA",
        "citation": "Breiman, L. (2012). Random Forests. Machine Learning, 45(1), 5-32. https://doi.org/10.1023/A:1010933404324",
    },
    {
        "id": "M05",
        "category": "MISMATCH",
        "format": "IEEE",
        "citation": '[17] S. Hochreiter and J. Schmidhuber, "Long Short-Term Memory," Neural Computation, pp. 100-120, 1997. doi: 10.1162/neco.1997.9.8.1735',
    },
    {
        "id": "M06",
        "category": "MISMATCH",
        "format": "APA",
        "citation": "Ozturk, H., & Celik, S. (1995). Support-vector networks. Machine Learning, 20(3), 273-297. https://doi.org/10.1007/BF00994018",
    },
    {
        "id": "M07",
        "category": "MISMATCH",
        "format": "APA",
        "citation": "Silver, D., Huang, A., & Maddison, C. J. (2023). Mastering the game of Go with deep neural networks and tree search. Nature. https://doi.org/10.1038/nature16961",
    },
    {
        "id": "M08",
        "category": "MISMATCH",
        "format": "IEEE",
        "citation": '[20] J. Dean and S. Ghemawat, "MapReduce: Simplified Data Processing on Large Clusters," Communications of the ACM, pp. 107-113, 2019. doi: 10.1145/1327452.1327492',
    },
    {
        "id": "M09",
        "category": "MISMATCH",
        "format": "APA",
        "citation": "Krizhevsky, A., Sutskever, I., & Hinton, G. E. (2017). ImageNet classification with deep convolutional neural networks. Communications of the ACM, 500-520. https://doi.org/10.1145/3065386",
    },
    {
        "id": "M10",
        "category": "MISMATCH",
        "format": "APA",
        "citation": "Arslan, T., & Sahin, K. (2019). BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding. NAACL-HLT.",
    },

    # --- 3. KIRIK / GEÇERSİZ DOI AMA GERÇEK ESER (4 Örnek) ---
    {
        "id": "D01",
        "category": "INVALID_DOI",
        "format": "IEEE",
        "citation": '[23] K. He, X. Zhang, S. Ren, and J. Sun, "Deep Residual Learning for Image Recognition," IEEE CVPR, 2016. doi: 10.1109/CVPR.2016.999999',
    },
    {
        "id": "D02",
        "category": "INVALID_DOI",
        "format": "APA",
        "citation": "LeCun, Y., Bengio, Y., & Hinton, G. (2015). Deep learning. Nature, 521, 436-444. https://doi.org/10.1038/nature9999999",
    },
    {
        "id": "D03",
        "category": "INVALID_DOI",
        "format": "APA",
        "citation": "Breiman, L. (2001). Random Forests. Machine Learning, 45(1), 5-32. https://doi.org/10.1023/A:9999999999999",
    },
    {
        "id": "D04",
        "category": "INVALID_DOI",
        "format": "IEEE",
        "citation": '[26] S. Hochreiter and J. Schmidhuber, "Long Short-Term Memory," Neural Computation, 1997. doi: 10.1162/neco.1997.000000',
    },

    # --- 4. UYDURMA / YAPAY ZEKÂ HALÜSİNASYONU KAYNAKLAR (10 Örnek: DOI'li + DOI'siz, EN + TR) ---
    {
        "id": "F01",
        "category": "FAKE",
        "format": "IEEE",
        "citation": '[27] M. Z. K. Alperen, "Quantum Blockchain Hyper-Optimization for Smart Agriculture 2099," Journal of Imaginary Computing, pp. 12-45, 2024. doi: 10.9999/fake.2024.0001',
    },
    {
        "id": "F02",
        "category": "FAKE",
        "format": "APA",
        "citation": "Korkut, B., & Soylu, E. (2023). Holografik Nöral Ağlar ile Mars Topraklarında Akıllı Sulama Optimizasyonu. Uluslararası Hayali Mühendislik Dergisi, 14(2), 55-72.",
    },
    {
        "id": "F03",
        "category": "FAKE",
        "format": "IEEE",
        "citation": '[29] R. T. Vance and L. K. Moreau, "Self-Evolving Photonic Compilers for Zero-Gravity Edge Devices," IEEE Trans. Fictional Systems, pp. 101-118, 2025. doi: 10.1109/TFS.2025.8877665',
    },
    {
        "id": "F04",
        "category": "FAKE",
        "format": "APA",
        "citation": "Hendricks, P., & Okafor, N. (2022). Telepathic Transformer Architectures for Subterranean Acoustic Routing. Journal of Synthetic Citations, 9(4), 210-228.",
    },
    {
        "id": "F05",
        "category": "FAKE",
        "format": "APA",
        "citation": "Karahan, M. (2024). Kuantum Blokzincir Tabanlı Anlık Trafik Işınlama Algoritmaları ve Kentsel Analizi. Türk Bilgisayar ve Hayali Bilimler Dergisi, 8(1), 1-19.",
    },
    {
        "id": "F06",
        "category": "FAKE",
        "format": "IEEE",
        "citation": '[32] A. B. Lindqvist, "Neuromorphic Plasma Batteries in Autonomous Submarine Swarms," Proc. Intl. Conf. Nonexistent Tech, 2023. doi: 10.5555/icnt.2023.404040',
    },
    {
        "id": "F07",
        "category": "FAKE",
        "format": "APA",
        "citation": "Sato, H., & Mendoza, C. (2021). Hyper-Dimensional Genetic Compilers for Post-Silicon Cloud Cryptography. Annals of Fabricated Research, 12(3), 88-104.",
    },
    {
        "id": "F08",
        "category": "FAKE",
        "format": "IEEE",
        "citation": '[34] D. K. Petrov and S. R. Patel, "Autonomous Gravitational Wave Caching in 7G Satellites," Future Imaginary Networks, pp. 300-315, 2024.',
    },
    {
        "id": "F09",
        "category": "FAKE",
        "format": "APA",
        "citation": "Yildirim, Z., & Aksoy, C. (2025). Sentetik DNA Bellekleri ile Gerçek Zamanlı Türkçe Duygu Sentezleyici Ağlar. Anadolu Yapay Zeka Bülteni, 3(2), 41-58. https://doi.org/10.9999/ayzb.2025.9191",
    },
    {
        "id": "F10",
        "category": "FAKE",
        "format": "IEEE",
        "citation": '[36] G. F. Rossi, "Chrono-Distributed Ledger Protocols for Interplanetary Supply Chains," IEEE Access Imaginary, vol. 11, pp. 1420-1435, 2023.',
    },
]

EXPECTED_STATUS_MAP = {
    "VALID": {"VERIFIED", "VERIFIED_BY_TITLE_AUTHOR"},
    "MISMATCH": {"METADATA_MISMATCH", "TITLE_MISMATCH_WARNING"},
    "INVALID_DOI": {"INVALID_DOI_BUT_PAPER_EXISTS"},
    "FAKE": {"FAKE_OR_NOT_FOUND", "UNVERIFIED_NO_MATCH"},
}


async def run_benchmark() -> None:
    print("=" * 78)
    print("AKADEMİK KAYNAKÇA DOĞRULAMA SİSTEMİ - OTOMATİK BENCHMARK BAŞLATILIYOR")
    print(f"Toplam Test Örneği: {len(BENCHMARK_DATASET)}")
    print("=" * 78)

    # Soğuk başlatma (cold-start) ölçümü için önbelleği temizle
    METADATA_CACHE.clear()

    parsed_items = []
    for item in BENCHMARK_DATASET:
        parsed = parse_bibliography_line(item["citation"], auto_index=1)
        assert parsed is not None, f"Ayrıştırılamadı: {item['id']}"
        parsed_items.append((item, parsed))

    # 1. Soğuk çalıştırma (Cold Run — Toplu DOI ön-doldurma + 12 veri tabanı)
    cold_start = time.perf_counter()

    all_dois = [p.get("doi") for _, p in parsed_items if p.get("doi")]
    prefetch_t0 = time.perf_counter()
    prefetched = await prefetch_dois_batch(all_dois)
    prefetch_sec = round(time.perf_counter() - prefetch_t0, 2)

    detailed_rows: list[dict[str, Any]] = []
    per_item_latencies: list[float] = []

    async def _eval_one(item: dict[str, str], parsed: dict[str, Any]) -> dict[str, Any]:
        t0 = time.perf_counter()
        res = await verify_reference_with_crossref(parsed, similarity_threshold=80)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        per_item_latencies.append(elapsed_ms / 1000.0)

        predicted_status = res.get("status", "UNKNOWN")
        expected_set = EXPECTED_STATUS_MAP[item["category"]]
        exact_match = predicted_status in expected_set

        # İkili sınıflandırma (Pozitif = Sorunlu/Hatalı/Uydurma, Negatif = Geçerli/Doğru)
        actual_is_issue = item["category"] != "VALID"
        predicted_is_issue = predicted_status not in {"VERIFIED", "VERIFIED_BY_TITLE_AUTHOR", "WEB_OR_DOCUMENTATION_SOURCE"}

        return {
            "id": item["id"],
            "category": item["category"],
            "format": item["format"],
            "predicted_status": predicted_status,
            "source_database": res.get("source_database") or "-",
            "title_similarity": res.get("title_similarity_percent"),
            "exact_category_match": exact_match,
            "actual_is_issue": actual_is_issue,
            "predicted_is_issue": predicted_is_issue,
            "latency_ms": elapsed_ms,
            "message": res.get("message", ""),
        }

    detailed_rows = await asyncio.gather(*(_eval_one(it, pr) for it, pr in parsed_items))
    cold_total_sec = round(time.perf_counter() - cold_start, 2)

    # 2. Sıcak çalıştırma (Warm / Cache Run)
    warm_start = time.perf_counter()
    await asyncio.gather(*(verify_reference_with_crossref(pr, similarity_threshold=80) for _, pr in parsed_items))
    warm_total_sec = round(time.perf_counter() - warm_start, 3)

    # Metrik hesaplama
    tp = sum(1 for r in detailed_rows if r["actual_is_issue"] and r["predicted_is_issue"])
    tn = sum(1 for r in detailed_rows if not r["actual_is_issue"] and not r["predicted_is_issue"])
    fp = sum(1 for r in detailed_rows if not r["actual_is_issue"] and r["predicted_is_issue"])
    fn = sum(1 for r in detailed_rows if r["actual_is_issue"] and not r["predicted_is_issue"])

    total = len(detailed_rows)
    accuracy = (tp + tn) / total if total else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    exact_hits = sum(1 for r in detailed_rows if r["exact_category_match"])
    exact_accuracy = exact_hits / total if total else 0.0

    # Kategori bazlı özet
    cat_stats = {}
    for cat in ("VALID", "MISMATCH", "INVALID_DOI", "FAKE"):
        subset = [r for r in detailed_rows if r["category"] == cat]
        hits = sum(1 for r in subset if r["exact_category_match"])
        cat_stats[cat] = {
            "total": len(subset),
            "correct": hits,
            "accuracy_percent": round((hits / len(subset)) * 100, 1) if subset else 0.0,
        }

    avg_latency = round(statistics.mean(per_item_latencies), 2) if per_item_latencies else 0.0
    median_latency = round(statistics.median(per_item_latencies), 2) if per_item_latencies else 0.0
    min_latency = round(min(per_item_latencies), 2) if per_item_latencies else 0.0
    max_latency = round(max(per_item_latencies), 2) if per_item_latencies else 0.0

    summary = {
        "total_samples": total,
        "binary_issue_detection": {
            "TP": tp,
            "TN": tn,
            "FP": fp,
            "FN": fn,
            "accuracy_percent": round(accuracy * 100, 2),
            "precision_percent": round(precision * 100, 2),
            "recall_percent": round(recall * 100, 2),
            "f1_score_percent": round(f1 * 100, 2),
        },
        "multiclass_exact_accuracy_percent": round(exact_accuracy * 100, 2),
        "category_breakdown": cat_stats,
        "performance": {
            "doi_batch_prefetched": prefetched,
            "doi_batch_prefetch_seconds": prefetch_sec,
            "cold_total_seconds": cold_total_sec,
            "warm_cache_total_seconds": warm_total_sec,
            "cache_speedup_factor": round(cold_total_sec / warm_total_sec, 1) if warm_total_sec > 0 else 0.0,
            "avg_per_reference_seconds": avg_latency,
            "median_per_reference_seconds": median_latency,
            "min_per_reference_seconds": min_latency,
            "max_per_reference_seconds": max_latency,
        },
        "details": detailed_rows,
    }

    # Dosyaları kaydet
    out_dir = os.path.dirname(os.path.abspath(__file__))
    json_path = os.path.join(out_dir, "benchmark_results.json")
    csv_path = os.path.join(out_dir, "benchmark_results.csv")
    md_path = os.path.join(out_dir, "benchmark_summary.md")

    with open(json_path, "w", encoding="utf-8") as fj:
        json.dump(summary, fj, ensure_ascii=False, indent=2)

    with open(csv_path, "w", encoding="utf-8", newline="") as fc:
        writer = csv.DictWriter(fc, fieldnames=list(detailed_rows[0].keys()))
        writer.writeheader()
        writer.writerows(detailed_rows)

    md_lines = [
        "# Deneysel Sonuçlar ve Başarı Metrikleri Raporu",
        "",
        f"Bu değerlendirme, **{total} adet** etiketli APA/IEEE kaynakça örneği üzerinde 12 küresel akademik veri tabanı kullanılarak gerçekleştirilmiştir.",
        "",
        "## 1. İkili Sınıflandırma Metrikleri (Sorunlu / Uydurma Kaynak Tespiti)",
        "",
        "| Metrik | Değer |",
        "| :--- | ---: |",
        f"| **Accuracy (Doğruluk)** | **%{summary['binary_issue_detection']['accuracy_percent']}** |",
        f"| **Precision (Kesinlik)** | **%{summary['binary_issue_detection']['precision_percent']}** |",
        f"| **Recall (Duyarlılık)** | **%{summary['binary_issue_detection']['recall_percent']}** |",
        f"| **F1-Score** | **%{summary['binary_issue_detection']['f1_score_percent']}** |",
        f"| 4-Sınıflı Tam Kategori Doğruluğu | %{summary['multiclass_exact_accuracy_percent']} |",
        "",
        f"**Karmaşıklık Matrisi (Confusion Matrix):** TP={tp}, TN={tn}, FP={fp}, FN={fn}",
        "",
        "## 2. Kategori Bazlı Doğruluk Tablosu",
        "",
        "| Kategori | Test Sayısı | Doğru Tespit | Başarı Oranı |",
        "| :--- | ---: | ---: | ---: |",
        f"| Gerçek & Doğru Kaynak (`VALID`) | {cat_stats['VALID']['total']} | {cat_stats['VALID']['correct']} | %{cat_stats['VALID']['accuracy_percent']} |",
        f"| Hatalı Metadata (`MISMATCH`) | {cat_stats['MISMATCH']['total']} | {cat_stats['MISMATCH']['correct']} | %{cat_stats['MISMATCH']['accuracy_percent']} |",
        f"| Kırık DOI Kurtarma (`INVALID_DOI`) | {cat_stats['INVALID_DOI']['total']} | {cat_stats['INVALID_DOI']['correct']} | %{cat_stats['INVALID_DOI']['accuracy_percent']} |",
        f"| Uydurma / Halüsinasyon (`FAKE`) | {cat_stats['FAKE']['total']} | {cat_stats['FAKE']['correct']} | %{cat_stats['FAKE']['accuracy_percent']} |",
        "",
        "## 3. Performans ve Süre Ölçümleri",
        "",
        "| Ölçüm | Değer |",
        "| :--- | ---: |",
        f"| Toplam Tarama Süresi (Soğuk / 36 Kaynak) | {cold_total_sec} sn |",
        f"| Toplam Tarama Süresi (Önbellekli / 36 Kaynak) | {warm_total_sec} sn |",
        f"| Önbellek Hızlanma Çarpanı | {summary['performance']['cache_speedup_factor']}x |",
        f"| Kaynak Başına Ortalama Süre | {avg_latency} sn |",
        f"| Kaynak Başına Medyan Süre | {median_latency} sn |",
        "",
    ]

    with open(md_path, "w", encoding="utf-8") as fm:
        fm.write("\n".join(md_lines))

    # Konsol Özeti
    print(f"\n[İkili Sınıflandırma — Hatalı/Uydurma Kaynak Tespiti]")
    print(f"  Accuracy  : %{summary['binary_issue_detection']['accuracy_percent']}  (TP={tp}, TN={tn}, FP={fp}, FN={fn})")
    print(f"  Precision : %{summary['binary_issue_detection']['precision_percent']}")
    print(f"  Recall    : %{summary['binary_issue_detection']['recall_percent']}")
    print(f"  F1-Score  : %{summary['binary_issue_detection']['f1_score_percent']}")
    print(f"  4-Sınıflı Tam Kategori Doğruluğu: %{summary['multiclass_exact_accuracy_percent']} ({exact_hits}/{total})")

    print("\n[Kategori Bazlı Sonuçlar]")
    for cat, st in cat_stats.items():
        print(f"  {cat:<12}: {st['correct']}/{st['total']} (%{st['accuracy_percent']})")

    print("\n[Performans]")
    print(f"  Toplam Süre (Soğuk)    : {cold_total_sec} sn  (Toplu DOI ön-doldurma: {prefetched} kayıt / {prefetch_sec} sn)")
    print(f"  Toplam Süre (Önbellek) : {warm_total_sec} sn  ({summary['performance']['cache_speedup_factor']}x hızlanma)")
    print(f"  Kaynak Başına Ortalama : {avg_latency} sn  (Medyan: {median_latency} sn, Min: {min_latency} sn, Max: {max_latency} sn)")

    # Hatalı tahmin varsa listele
    mismatched_cases = [r for r in detailed_rows if not r["exact_category_match"]]
    if mismatched_cases:
        print("\n[Beklenenden Farklı Dönen Vakalar]")
        for r in mismatched_cases:
            print(f"  - {r['id']} ({r['category']}): Tahmin={r['predicted_status']} | DB={r['source_database']}")

    print("\n[Üretilen Rapor Dosyaları]")
    print(f"  - {md_path}")
    print(f"  - {csv_path}")
    print(f"  - {json_path}")
    print("=" * 78)


if __name__ == "__main__":
    asyncio.run(run_benchmark())