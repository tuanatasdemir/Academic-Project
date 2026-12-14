import os
import sys
import pytest

# Proje kök dizinini Python arama yoluna ekle
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.parsers.citation_regex import (
    parse_bibliography_line,
    extract_citations,
    extract_apa_citations,
    parse_document_sections,
    verify_in_text_mentions,
)
from app.services.crossref_service import (
    compute_title_similarity,
    evaluate_author_match,
    evaluate_year_match,
)


# ---------------------------------------------------------------------------
# 1. APA VE IEEE KÜNYE AYRIŞTIRMA TESTLERİ
# ---------------------------------------------------------------------------

def test_parse_ieee_citation_with_doi_and_pages():
    line = (
        '[1] K. He, X. Zhang, S. Ren, and J. Sun, '
        '"Deep Residual Learning for Image Recognition," '
        'IEEE CVPR, pp. 770-778, 2016. doi: 10.1109/CVPR.2016.90'
    )
    parsed = parse_bibliography_line(line, auto_index=1)
    assert parsed is not None
    assert parsed["ref_id"] == 1
    assert parsed["year"] == 2016
    assert parsed["doi"] == "10.1109/CVPR.2016.90"
    assert parsed["claimed_pages"] == "770-778"
    assert "Deep Residual Learning" in parsed["extracted_title"]
    assert any(a.lower() == "he" for a in parsed["authors"])


def test_parse_apa_citation_with_url_doi():
    line = (
        "Vaswani, A., Shazeer, N., Parmar, N., & Uszkoreit, J. (2017). "
        "Attention Is All You Need. Advances in Neural Information Processing Systems, "
        "5998-6008. https://doi.org/10.48550/arXiv.1706.03762"
    )
    parsed = parse_bibliography_line(line, auto_index=1)
    assert parsed is not None
    assert parsed["year"] == 2017
    assert parsed["doi"] == "10.48550/arXiv.1706.03762"
    assert parsed["claimed_pages"] == "5998-6008"
    assert "Attention Is All You Need" in parsed["extracted_title"]
    assert any(a.lower() == "vaswani" for a in parsed["authors"])


def test_parse_short_invalid_line_returns_none():
    assert parse_bibliography_line("Kısa satır", auto_index=1) is None


# ---------------------------------------------------------------------------
# 2. METİN BENZERLİĞİ, YAZAR VE YIL DEĞERLENDİRME TESTLERİ
# ---------------------------------------------------------------------------

def test_title_similarity_turkish_and_punctuation_normalization():
    sim = compute_title_similarity(
        "Yapay Zekâ ve Derin Öğrenme Tabanlı Kaynakça Doğrulama!",
        "yapay zeka ve derin ogrenme tabanli kaynakca dogrulama"
    )
    assert sim == 100


def test_title_similarity_unrelated_titles_low_score():
    sim = compute_title_similarity(
        "Attention Is All You Need",
        "Quantum Blockchain Hyper-Optimization for Smart Agriculture"
    )
    assert sim < 40


def test_author_match_correct_and_incorrect():
    status_ok, score_ok = evaluate_author_match(
        claimed_authors=["He", "Zhang"],
        real_authors=["He", "Zhang", "Ren", "Sun"],
        raw_text="He, K., Zhang, X. (2016)"
    )
    assert status_ok == "DOĞRU"
    assert score_ok == 100

    status_bad, score_bad = evaluate_author_match(
        claimed_authors=["Yilmaz", "Demir"],
        real_authors=["He", "Zhang", "Ren", "Sun"],
        raw_text="Yilmaz, A., Demir, B. (2016)"
    )
    assert "HATALI" in status_bad
    assert score_bad == 0


def test_year_match_exact_tolerance_and_mismatch():
    st_exact, sc_exact = evaluate_year_match(2016, 2016)
    assert st_exact == "DOĞRU" and sc_exact == 100

    st_tol, sc_tol = evaluate_year_match(2017, 2016)
    assert "KABUL_EDİLEBİLİR" in st_tol and sc_tol == 85

    st_bad, sc_bad = evaluate_year_match(2022, 2016)
    assert "HATALI" in st_bad and sc_bad == 0


# ---------------------------------------------------------------------------
# 3. METİN İÇİ ATIF VE KAYNAKÇA TUTARLILIĞI TESTLERİ
# ---------------------------------------------------------------------------

def test_numbered_citation_extraction_and_ranges():
    body = "Derin öğrenme modelleri [1], [3-5] ve [8, 9] çalışmalarında incelenmiştir."
    cited = extract_citations(body)
    assert cited == {1, 3, 4, 5, 8, 9}


def test_apa_citation_extraction():
    body = "Bu yöntem (Vaswani et al., 2017) ve He (2016) tarafından önerilmiştir."
    apa_list = extract_apa_citations(body)
    assert len(apa_list) >= 2


def test_document_consistency_missing_and_unused_references():
    paragraphs = [
        "Giriş",
        "Bu çalışmada derin artık ağlar [1] ve [3] kaynaklarına dayanmaktadır.",
        "Kaynakça",
        '[1] K. He, X. Zhang, S. Ren, and J. Sun, "Deep Residual Learning for Image Recognition," IEEE CVPR, 2016.',
        '[2] A. Vaswani et al., "Attention Is All You Need," NeurIPS, 2017.'
    ]
    body_text, bib_entries, duplicate_refs = parse_document_sections(paragraphs)
    cited = extract_citations(body_text)
    mention_analysis = verify_in_text_mentions(body_text, bib_entries)

    bib_keys = set(bib_entries.keys())
    all_cited = cited.union(mention_analysis["matched_bib_ids_via_apa"])

    missing_in_bib = sorted(list(cited - bib_keys))
    unused_in_text = sorted(list(bib_keys - all_cited))

    assert missing_in_bib == [3]
    assert unused_in_text == [2]
    assert duplicate_refs == []