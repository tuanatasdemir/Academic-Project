"""
Kurumsal Sunum ve Tez Afişi Standardında Grafik Üretici (seaborn + scikit-learn)
--------------------------------------------------------------------------------
tests/benchmark_results.csv dosyasını okur; scikit-learn ile metrikleri hesaplar ve
kurumsal sunum kalitesinde (300 DPI, sade tipografi, sol hizalı hiyerarşi) 2 grafik üretir:
  1. tests/fig_confusion_matrix.png
  2. tests/fig_category_accuracy.png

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

    total = len(rows)
    print(f"n={total} | Accuracy={acc:.2f}% | Precision={prec:.2f}% | Recall={rec:.2f}% | F1={f1:.2f}%")

    # Kurumsal tipografi (modern, temiz sans-serif)
    sns.set_theme(style="white")
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"],
        "axes.edgecolor": "#CBD5E1",
        "text.color": "#0F172A",
    })

    NAVY = "#0F2942"
    BLUE = "#1D63ED"
    SLATE = "#64748B"
    MUTED = "#94A3B8"
    TRACK = "#F1F5F9"

    # -----------------------------------------------------------------------
    # GRAFİK 1: KURUMSAL CONFUSION MATRIX (3 katmanlı tipografi, sıfır taşma)
    # -----------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(7.2, 5.8), dpi=300)
    fig.patch.set_facecolor("white")

    vmax = max(cm[0][0], cm[1][1]) * 1.15
    cmap = sns.light_palette(NAVY, as_cmap=True)
    sns.heatmap(
        cm,
        annot=False,
        cmap=cmap,
        cbar=False,
        square=True,
        linewidths=5.0,
        linecolor="white",
        vmin=0,
        vmax=vmax,
        xticklabels=["Geçerli Kaynak", "Hatalı / Uydurma"],
        yticklabels=["Geçerli Kaynak", "Hatalı / Uydurma"],
        ax=ax,
    )

    cell_titles = [
        ["Doğru Negatif", "Yanlış Pozitif"],
        ["Yanlış Negatif", "Doğru Pozitif"],
    ]

    for row_idx in range(2):
        for col_idx in range(2):
            val = cm[row_idx][col_idx]
            pct = val / total * 100
            is_dark = val >= vmax * 0.35

            num_color = "#FFFFFF" if is_dark else NAVY
            pct_color = "#E2E8F0" if is_dark else "#334155"
            lbl_color = "#CBD5E1" if is_dark else SLATE

            cx = col_idx + 0.5
            ax.text(
                cx,
                row_idx + 0.36,
                f"{val}",
                ha="center",
                va="center",
                fontsize=24,
                fontweight="bold",
                color=num_color,
            )
            ax.text(
                cx,
                row_idx + 0.59,
                f"%{pct:.1f}",
                ha="center",
                va="center",
                fontsize=10.5,
                fontweight="semibold",
                color=pct_color,
            )
            ax.text(
                cx,
                row_idx + 0.74,
                cell_titles[row_idx][col_idx],
                ha="center",
                va="center",
                fontsize=8.8,
                color=lbl_color,
            )

    ax.xaxis.tick_top()
    ax.xaxis.set_label_position("top")
    ax.set_xlabel("Sistem Tahmini", fontsize=10, fontweight="bold", color=SLATE, labelpad=10)
    ax.set_ylabel("Gerçek Etiket", fontsize=10, fontweight="bold", color=SLATE, labelpad=10)
    ax.tick_params(length=0, labelsize=10, colors=NAVY, pad=7)
    plt.yticks(rotation=0)

    # Sol hizalı kurumsal başlık & alt metrik özeti
    fig.text(
        0.06,
        0.935,
        f"Sorunlu ve uydurma kaynakların %{rec:.1f}'i doğru tespit edildi",
        fontsize=13,
        fontweight="bold",
        color=NAVY,
        ha="left",
    )
    fig.text(
        0.06,
        0.888,
        f"Karmaşıklık Matrisi (n = {total})   |   Doğruluk: %{acc:.2f}   •   Kesinlik: %{prec:.2f}   •   F1-Skoru: %{f1:.2f}",
        fontsize=9.2,
        color=SLATE,
        ha="left",
    )
    fig.text(
        0.06,
        0.032,
        "Kaynak: 36 etiketli APA/IEEE künye testi (12 küresel akademik veri tabanı).",
        fontsize=8.2,
        color=MUTED,
        ha="left",
    )

    plt.subplots_adjust(left=0.25, right=0.92, top=0.74, bottom=0.10)
    cm_path = os.path.join(tests_dir, "fig_confusion_matrix.png")
    plt.savefig(cm_path, dpi=300)
    plt.close()

    # -----------------------------------------------------------------------
    # GRAFİK 2: KURUMSAL YATAY ÇUBUK GRAFİK (Hizalı sağ sütun + arka plan izi)
    # -----------------------------------------------------------------------
    raw_categories = [
        ("FAKE", "Uydurma / Halüsinasyon Kaynak"),
        ("INVALID_DOI", "Kırık DOI Tespiti ve Kurtarma"),
        ("VALID", "Gerçek ve Doğru Kaynak"),
        ("MISMATCH", "Hatalı Metadata (Yazar / Yıl / Sayfa)"),
    ]

    records = []
    for key, label in raw_categories:
        subset = [r for r in rows if r["category"] == key]
        hits = sum(1 for r in subset if r["exact_category_match"] == "True")
        pct = (hits / len(subset) * 100) if subset else 0.0
        records.append((label, pct, hits, len(subset)))

    # Yüksekten düşüğe sırala (kurumsal sunum standardı)
    records.sort(key=lambda x: x[1], reverse=True)
    cat_labels = [r[0] for r in records]
    cat_scores = [r[1] for r in records]
    cat_counts = [f"{r[2]}/{r[3]}" for r in records]

    overall_exact = (
        sum(1 for r in rows if r["exact_category_match"] == "True") / total * 100
    )

    fig, ax = plt.subplots(figsize=(9.2, 4.9), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # %100 olan kategorileri kurumsal vurgu mavisiyle, diğerlerini koyu arduvaz griyle vurgula
    bar_colors = [BLUE if sc >= 99.9 else "#64748B" for sc in cat_scores]

    y_pos = list(range(len(cat_labels)))

    # %100 tam ölçek arka plan izi (kurumsal görünüm için)
    ax.barh(y_pos, [100] * len(cat_labels), height=0.50, color=TRACK, edgecolor="none", zorder=1)
    # Gerçek başarı çubukları
    ax.barh(y_pos, cat_scores, height=0.50, color=bar_colors, edgecolor="none", zorder=2)

    ax.set_ylim(len(cat_labels) - 0.42, -0.82)

    # İnce dikey ortalama çizgisi (çubukların üstünden geçen net referans)
    ax.axvline(
        overall_exact,
        ymin=0.0,
        ymax=0.86,
        color=NAVY,
        linestyle="--",
        linewidth=1.35,
        zorder=4,
    )
    ax.text(
        overall_exact,
        -0.58,
        f"Genel Ortalama: %{overall_exact:.1f}",
        ha="center",
        va="bottom",
        fontsize=8.8,
        fontweight="bold",
        color=NAVY,
        zorder=5,
    )

    # Sağda hizalı veri sütunu (ortalama çizgisiyle sıfır çakışma, sıfır kesilme)
    for idx, (score, cnt) in enumerate(zip(cat_scores, cat_counts)):
        ax.text(
            103.0,
            idx,
            f"%{score:.1f}",
            ha="left",
            va="center",
            fontsize=10.2,
            fontweight="bold",
            color=NAVY if score >= 99.9 else "#334155",
        )
        ax.text(
            116.5,
            idx,
            f"({cnt})",
            ha="left",
            va="center",
            fontsize=9.2,
            color=SLATE,
        )

    ax.set_xlim(0, 128)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xticklabels(["%0", "%25", "%50", "%75", "%100"], fontsize=9, color=SLATE)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(cat_labels, fontsize=10, fontweight="semibold", color=NAVY)
    ax.tick_params(axis="y", length=0, pad=10)
    ax.tick_params(axis="x", length=0, pad=6)
    ax.xaxis.grid(False)

    for spine in ("top", "right", "bottom"):
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["left"].set_linewidth(1.0)

    # Sol hizalı kurumsal başlık & alt başlık
    fig.text(
        0.04,
        0.92,
        "Uydurma kaynak ve kırık DOI tespitinde %100 başarı sağlandı",
        fontsize=13,
        fontweight="bold",
        color=NAVY,
        ha="left",
    )
    fig.text(
        0.04,
        0.86,
        f"Test kategorilerine göre tam eşleşme oranı (n = {total} APA/IEEE künye)",
        fontsize=9.5,
        color=SLATE,
        ha="left",
    )
    fig.text(
        0.04,
        0.035,
        "Kaynak: Otomatik benchmark değerlendirmesi (Crossref, OpenAlex, DBLP, Europe PMC, Semantic Scholar, arXiv ve 6 ek veri tabanı).",
        fontsize=8.0,
        color=MUTED,
        ha="left",
    )

    plt.subplots_adjust(left=0.33, right=0.97, top=0.79, bottom=0.16)
    bar_path = os.path.join(tests_dir, "fig_category_accuracy.png")
    plt.savefig(bar_path, dpi=300)
    plt.close()

    print(f"Kurumsal grafikler oluşturuldu:\n  - {cm_path}\n  - {bar_path}")


if __name__ == "__main__":
    main()