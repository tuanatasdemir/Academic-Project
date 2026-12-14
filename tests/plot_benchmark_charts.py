"""
Akademik Tez ve IEEE Makale Standardında Grafik Üretici (seaborn + scikit-learn)
--------------------------------------------------------------------------------
tests/benchmark_results.csv dosyasını okur; scikit-learn ile metrikleri hesaplar ve
seaborn/matplotlib kullanarak sade, akademik yayın kalitesinde (300 DPI) iki grafik üretir:
  1. tests/fig_confusion_matrix.png  (Klasik mavi ısı haritası - Confusion Matrix)
  2. tests/fig_category_accuracy.png (Kategori bazlı başarı sütun grafiği)

Gerekli paketler (kurulu değilse):
    python -m pip install matplotlib seaborn scikit-learn

Çalıştırma (proje ana klasöründen):
    python tests/plot_benchmark_charts.py
"""

import csv
import os
import matplotlib.pyplot as plt
import seaborn as sns
try:
    from sklearn.metrics import (
        accuracy_score,
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
    )
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False


def main() -> None:
    tests_dir = os.path.dirname(os.path.abspath(__file__))
    csv_path = os.path.join(tests_dir, "benchmark_results.csv")

    if not os.path.exists(csv_path):
        raise FileNotFoundError(
            f"'{csv_path}' bulunamadı. Önce 'python tests/benchmark_metrics.py' komutunu çalıştırın."
        )

    with open(csv_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    # 1. scikit-learn ile gerçek etiketler ve tahminler
    y_true = [1 if r["actual_is_issue"] == "True" else 0 for r in rows]
    y_pred = [1 if r["predicted_is_issue"] == "True" else 0 for r in rows]

    if HAS_SKLEARN:
        cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
        acc = accuracy_score(y_true, y_pred) * 100
        prec = precision_score(y_true, y_pred, zero_division=0) * 100
        rec = recall_score(y_true, y_pred, zero_division=0) * 100
        f1 = f1_score(y_true, y_pred, zero_division=0) * 100
    else:
        tn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 0)
        fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 1)
        fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 0)
        tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 1)
        cm = [[tn, fp], [fn, tp]]
        acc = (tp + tn) / len(y_true) * 100
        prec = tp / (tp + fp) * 100 if (tp + fp) else 0.0
        rec = tp / (tp + fn) * 100 if (tp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0

    print(f"n={len(rows)} | Accuracy={acc:.2f}% | Precision={prec:.2f}% | Recall={rec:.2f}% | F1={f1:.2f}%")

    # Klasik akademik yayın stili (sade, beyaz arka plan, serif font)
    sns.set_theme(style="white", context="paper")
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "DejaVu Serif", "Liberation Serif"],
        "axes.titlesize": 11.5,
        "axes.labelsize": 10.5,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
    })

    # -----------------------------------------------------------------------
    # GRAFİK 1: KLASİK SEABORN CONFUSION MATRIX
    # -----------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(5.4, 4.4), dpi=300)
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Blues",
        cbar=True,
        square=True,
        linewidths=0.8,
        linecolor="#333333",
        annot_kws={"size": 13, "weight": "bold"},
        xticklabels=["Geçerli Kaynak", "Hatalı / Uydurma"],
        yticklabels=["Geçerli Kaynak", "Hatalı / Uydurma"],
        ax=ax,
    )
    ax.set_xlabel("Tahmin Edilen Sınıf", labelpad=8)
    ax.set_ylabel("Gerçek Sınıf", labelpad=8)
    fig.suptitle(
        f"Karmaşıklık Matrisi (n = {len(rows)})",
        fontsize=11.5,
        y=0.99,
    )
    ax.set_title(
        f"Doğruluk: %{acc:.2f} | Kesinlik: %{prec:.2f} | Duyarlılık: %{rec:.2f} | F1: %{f1:.2f}",
        fontsize=8.6,
        pad=10,
    )
    plt.yticks(rotation=0)
    plt.tight_layout(rect=[0, 0, 1, 0.94])

    cm_path = os.path.join(tests_dir, "fig_confusion_matrix.png")
    plt.savefig(cm_path, dpi=300, bbox_inches="tight")
    plt.close()

    # -----------------------------------------------------------------------
    # GRAFİK 2: KLASİK AKADEMİK KATEGORİ BAŞARI SÜTUN GRAFİĞİ
    # -----------------------------------------------------------------------
    categories = [
        ("VALID", "Geçerli Kaynak\n(VALID)"),
        ("MISMATCH", "Hatalı Metadata\n(MISMATCH)"),
        ("INVALID_DOI", "Kırık DOI\n(INVALID_DOI)"),
        ("FAKE", "Uydurma Kaynak\n(FAKE)"),
    ]

    cat_labels = []
    cat_scores = []
    cat_counts = []

    for key, label in categories:
        subset = [r for r in rows if r["category"] == key]
        hits = sum(1 for r in subset if r["exact_category_match"] == "True")
        pct = (hits / len(subset) * 100) if subset else 0.0
        cat_labels.append(label)
        cat_scores.append(pct)
        cat_counts.append(f"{hits}/{len(subset)}")

    overall_exact = (
        sum(1 for r in rows if r["exact_category_match"] == "True") / len(rows) * 100
    )

    sns.set_theme(style="whitegrid", context="paper")
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "DejaVu Serif", "Liberation Serif"],
    })

    fig, ax = plt.subplots(figsize=(6.4, 4.2), dpi=300)
    palette = ["#2B4C7E", "#4A7298", "#5C8EAD", "#1D3557"]
    bars = sns.barplot(
        x=cat_labels,
        y=cat_scores,
        hue=cat_labels,
        palette=palette,
        legend=False,
        width=0.52,
        edgecolor="#222222",
        linewidth=0.7,
        ax=ax,
    )

    ax.axhline(
        overall_exact,
        color="#444444",
        linestyle="--",
        linewidth=1.1,
        label=f"Genel Ortalama: %{overall_exact:.2f}",
    )

    for patch, score, cnt in zip(bars.patches, cat_scores, cat_counts):
        x_center = patch.get_x() + patch.get_width() / 2.0
        y_top = max(score + 2.0, overall_exact + 2.0) if score < overall_exact else score + 2.0
        ax.text(
            x_center,
            y_top,
            f"%{score:.1f} ({cnt})",
            ha="center",
            va="bottom",
            fontsize=8.8,
            color="#111111",
        )

    ax.set_ylim(0, 115)
    ax.set_yticks([0, 20, 40, 60, 80, 100])
    ax.set_ylabel("Doğru Tespit Oranı (%)")
    ax.set_xlabel("Test Kategorisi")
    ax.set_title(f"Kategorilere Göre Doğrulama Başarısı (n = {len(rows)})", fontsize=11, pad=10)
    ax.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#CCCCCC", fontsize=8.8)
    sns.despine(ax=ax)
    plt.tight_layout()

    bar_path = os.path.join(tests_dir, "fig_category_accuracy.png")
    plt.savefig(bar_path, dpi=300, bbox_inches="tight")
    plt.close()

    print(f"Grafikler oluşturuldu:\n  - {cm_path}\n  - {bar_path}")


if __name__ == "__main__":
    main()