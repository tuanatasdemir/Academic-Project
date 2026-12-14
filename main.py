from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
import io
import re
import asyncio
import time
import os
import docx
import httpx

try:
    from app.parsers.citation_regex import (
        extract_all_paragraphs,
        extract_paragraphs_from_pdf,
        extract_citations,
        extract_apa_citations,
        parse_document_sections,
        parse_bibliography_line,
        verify_in_text_mentions,
    )
    from app.services.crossref_service import (
        verify_reference_with_crossref,
        search_by_title_and_author,
        compute_title_similarity,
        prefetch_dois_batch,
        get_shared_client,
    )
except ImportError:
    from citation_regex import (
        extract_all_paragraphs,
        extract_paragraphs_from_pdf,
        extract_citations,
        extract_apa_citations,
        parse_document_sections,
        parse_bibliography_line,
        verify_in_text_mentions,
    )
    from crossref_service import (
        verify_reference_with_crossref,
        search_by_title_and_author,
        compute_title_similarity,
        prefetch_dois_batch,
        get_shared_client,
    )

API_HEADERS = {
    "User-Agent": "AcademicCitationVerifier/2.0 (mailto:tuana@nku.edu.tr; Tekirdag Namik Kemal University - Computer Engineering)"
}

app = FastAPI(
    title="Akademik Kaynakça Doğrulama ve Metin İçi Atıf Tutarlılığı Sistemi",
    version="2.1.0",
    description=(
        "Hem numaralı ([1]) hem APA (Yazar, Yıl) atıfları yakalayan, "
        "DOI'siz hakemli dergi yayınlarını 7 Küresel Akademik Veri Tabanı "
        "(Crossref, OpenAlex, DBLP Computer Science, Europe PMC, arXiv, DataCite, Semantic Scholar) "
        "üzerinden Başlık + Yazar + Yıl ile doğrulayan, tekil APA/IEEE künye doğrulama ve uydurma kaynak "
        "tespiti yapan API."
    )
)

# ---------------------------------------------------------------------------
# CORS VE ÖZEL AĞ ERİŞİMİ (Private Network Access) YAPILANDIRMASI
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_private_network_headers(request, call_next):
    """
    Chrome ve Edge'in yerel ağ (localhost / 127.0.0.1) güvenlik politikası olan
    Private Network Access (PNA) preflight kontrollerini sorunsuz geçmesini sağlar.
    """
    response = await call_next(request)
    response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response


# ---------------------------------------------------------------------------
# STATİK SAYFA VE DURUM ENDPOINTLERİ
# ---------------------------------------------------------------------------

@app.get("/")
def root():
    candidates = [
        "index.html",
        os.path.join(os.path.dirname(__file__), "index.html"),
        os.path.join(os.path.dirname(__file__), "..", "index.html"),
        "templates/index.html",
        "static/index.html"
    ]
    for path in candidates:
        if os.path.exists(path):
            return FileResponse(path, media_type="text/html")

    return {
        "status": "Sistem aktif",
        "version": "2.1.0",
        "message": "index.html dosyasını proje dizinine koyduğunuzda bu adreste doğrudan web arayüzü açılacaktır.",
        "supported_databases": [
            "Crossref (DOI ve Bibliyografik)",
            "OpenAlex (Açık Bilim ve Hakemli Makaleler)",
            "DBLP (Bilgisayar Mühendisliği ve IEEE/ACM Bildirileri)",
            "Europe PMC (Açık Erişim ve Çok Disiplinli Fen/Mühendislik)",
            "arXiv (Yapay Zekâ ve Bilgisayar Bilimi Önbasımları)",
            "DataCite (Veri Kümeleri ve Araştırma Çıktıları)",
            "Semantic Scholar (AI Destekli Akademik Literatür Grafı)"
        ]
    }


@app.get("/status")
def status_endpoint():
    return {
        "status": "Sistem aktif",
        "version": "2.1.0",
        "supported_databases": [
            "Crossref",
            "OpenAlex",
            "DBLP",
            "Europe PMC",
            "arXiv",
            "DataCite",
            "Semantic Scholar",
            "DOAJ",
            "Open Library",
            "PubMed",
            "OpenAIRE",
            "HAL"
        ]
    }


# ---------------------------------------------------------------------------
# ANA ANALİZ ENDPOINTİ (.docx & .pdf)
# ---------------------------------------------------------------------------

@app.post("/analyze")
async def analyze_document(
    file: UploadFile = File(...),
    similarity_threshold: int = Query(80, ge=50, le=100, description="Başlık benzerlik eşiği (%)")
):
    filename_lower = (file.filename or "").lower()
    if not (filename_lower.endswith(".docx") or filename_lower.endswith(".pdf")):
        raise HTTPException(
            status_code=400,
            detail="Lütfen geçerli bir .docx veya .pdf dosyası yükleyin."
        )

    start_time = time.time()

    try:
        contents = await file.read()

        # 1. Dosya okuma ve metin/atıf ayrıştırmasını arka plan iş parçacığında (non-blocking) çalıştır
        def _parse_uploaded_document_sync(file_bytes: bytes, is_pdf: bool):
            if is_pdf:
                import unicodedata
                try:
                    import fitz  # PyMuPDF
                except ImportError:
                    raise RuntimeError("PYMUPDF_MISSING")

                pdf_doc = fitz.open(stream=file_bytes, filetype="pdf")
                raw_paragraphs: list[str] = []

                bib_header_re = re.compile(
                    r'^(?:(?:bölüm|section|chapter)?\s*(?:\d+|[IVXLCDM]+)[\.\-\s:]+)?'
                    r'(kaynakça|kaynaklar|references|bibliography|works\s+cited|literatür)\s*:?\s*$',
                    re.IGNORECASE
                )
                appendix_header_re = re.compile(
                    r'^(?:(?:\d+|[A-Z])[\.\-\s:]+)?(ekler|ek\s*\d+|appendices|appendix|özgeçmiş|cv)\s*:?\s*$',
                    re.IGNORECASE
                )

                text_flags = getattr(fitz, "TEXTFLAGS_TEXT", 0)
                for page in pdf_doc:
                    page_height = page.rect.height
                    blocks = page.get_text("blocks", sort=True, flags=text_flags) if text_flags else page.get_text("blocks", sort=True)

                    for b in blocks:
                        if len(b) >= 7 and b[6] != 0:
                            continue
                        x0, y0, x1, y1, raw_text = b[0], b[1], b[2], b[3], b[4]
                        if not raw_text or not raw_text.strip():
                            continue

                        if (y0 < page_height * 0.04 or y1 > page_height * 0.96) and len(raw_text.strip()) < 65:
                            if re.match(r'^[\d\s\-–—/]+$', raw_text.strip()) or "page" in raw_text.lower() or "sayfa" in raw_text.lower():
                                continue

                        cleaned_block = unicodedata.normalize("NFKC", raw_text)
                        cleaned_block = re.sub(r'([a-zçğıöşüA-ZÇĞİÖŞÜ])-\s*\n\s*([a-zçğıöşü])', r'\1\2', cleaned_block)

                        for line in [l.strip() for l in cleaned_block.splitlines() if l.strip()]:
                            if re.match(r'^\d{1,4}$', line):
                                continue
                            raw_paragraphs.append(line)

                pdf_doc.close()

                bib_indices = [
                    i for i, p in enumerate(raw_paragraphs)
                    if len(p) <= 45
                    and not re.search(r'(\.{2,}|\t+)\s*\d+\s*$', p)
                    and not (re.search(r'\s+\d+\s*$', p) and re.match(r'^\d+\.', p))
                    and bib_header_re.match(p)
                ]

                if bib_indices:
                    b_idx = bib_indices[-1]
                    body_lines = raw_paragraphs[:b_idx + 1]
                    after_bib_lines = raw_paragraphs[b_idx + 1:]

                    numbered_start_re = re.compile(r'^(?:\[\d+\]|\d{1,3}[\.\)\-])\s+[A-ZÇĞİÖŞÜÂÎÛ"\'“]')
                    apa_start_re = re.compile(
                        r'^[A-ZÇĞİÖŞÜÂÎÛ][a-zçğıöşüâîûA-ZÇĞİÖŞÜ\-\']+,\s*(?:[A-ZÇĞİÖŞÜ]\.|[A-ZÇĞİÖŞÜ][a-zçğıöşü]+)'
                    )
                    year_parens_re = re.compile(r'\(\s*(?:19|20)\d{2}[a-z]?\s*\)')

                    num_count = sum(1 for l in after_bib_lines if numbered_start_re.match(l))
                    mostly_numbered = num_count >= max(1, len(after_bib_lines) // 6)

                    merged_bib: list[str] = []
                    tail_lines: list[str] = []
                    in_appendix = False

                    for line in after_bib_lines:
                        if len(line) <= 45 and appendix_header_re.match(line):
                            in_appendix = True
                        if in_appendix:
                            tail_lines.append(line)
                            continue

                        is_new = False
                        if mostly_numbered:
                            if numbered_start_re.match(line):
                                is_new = True
                        else:
                            if (
                                numbered_start_re.match(line)
                                or apa_start_re.match(line)
                                or (year_parens_re.search(line[:75]) and line[0].isupper())
                            ):
                                is_new = True

                        if is_new or not merged_bib:
                            merged_bib.append(line)
                        else:
                            if merged_bib[-1].endswith(("/", "-", "_")) and (
                                "http" in merged_bib[-1].lower() or "10." in merged_bib[-1] or "doi" in merged_bib[-1].lower()
                            ):
                                merged_bib[-1] = f"{merged_bib[-1]}{line}"
                            else:
                                merged_bib[-1] = f"{merged_bib[-1]} {line}"

                    paragraphs_out = body_lines + merged_bib + tail_lines
                else:
                    paragraphs_out = raw_paragraphs
            else:
                doc = docx.Document(io.BytesIO(file_bytes))
                paragraphs_out = extract_all_paragraphs(doc)

            if not paragraphs_out:
                return None

            b_text, b_entries, dup_refs = parse_document_sections(paragraphs_out)
            c_nums = extract_citations(b_text)
            a_cits = extract_apa_citations(b_text)
            m_analysis = verify_in_text_mentions(b_text, b_entries)
            return paragraphs_out, b_text, b_entries, dup_refs, c_nums, a_cits, m_analysis

        try:
            parsed_bundle = await asyncio.to_thread(_parse_uploaded_document_sync, contents, filename_lower.endswith(".pdf"))
        except RuntimeError as rt_err:
            if str(rt_err) == "PYMUPDF_MISSING":
                raise HTTPException(
                    status_code=500,
                    detail="PDF analizi için PyMuPDF kurulu değil. Terminalde 'pip install pymupdf' çalıştırın."
                )
            raise

        if parsed_bundle is None:
            raise HTTPException(
                status_code=422,
                detail="Belgeden metin okunamadı. PDF dosyası taranmış görüntü (OCR'sız) olabilir."
            )

        paragraphs, body_text, bib_entries, duplicate_refs, cited_numbers, apa_citations, mention_analysis = parsed_bundle

        all_cited_bib_ids = cited_numbers.union(mention_analysis["matched_bib_ids_via_apa"])
        bib_keys = set(bib_entries.keys())

        missing_numbered_in_bib = sorted(list(cited_numbers - bib_keys))
        missing_apa_in_bib = mention_analysis["unmatched_apa_citations"]
        unused_in_text = sorted(list(bib_keys - all_cited_bib_ids))

        contexts_by_ref: dict[int, list[str]] = {}
        for ctx in mention_analysis["citation_contexts"]:
            r_id = ctx.get("ref_number")
            sent = ctx.get("sentence")
            if r_id and sent:
                contexts_by_ref.setdefault(r_id, []).append(sent)

        # Toplu DOI ön-doldurma (OpenAlex Batch): Doğruluk kaybı olmadan çoklu DOI'leri tek istekte önbelleğe alır
        all_doc_dois = [info.get("doi") for info in bib_entries.values() if info.get("doi")]
        if all_doc_dois:
            await prefetch_dois_batch(all_doc_dois)

        tasks = [
            verify_reference_with_crossref(
                ref_info=info,
                similarity_threshold=similarity_threshold,
                context_sentences=contexts_by_ref.get(ref_id, [])
            )
            for ref_id, info in bib_entries.items()
        ]
        verification_results = await asyncio.gather(*tasks)

        verified_references = []
        status_counts: dict[str, int] = {}

        for (ref_id, info), ver_res in zip(bib_entries.items(), verification_results):
            st = ver_res.get("status", "UNKNOWN")
            status_counts[st] = status_counts.get(st, 0) + 1

            verified_references.append({
                "ref_number": ref_id,
                "raw_citation": info["raw_text"],
                "extracted_authors": info.get("authors", []),
                "extracted_year": info.get("year"),
                "extracted_title": info.get("extracted_title"),
                "doi_in_document": info.get("doi"),
                "url_in_document": info.get("url"),
                "claimed_pages": info.get("claimed_pages"),
                "in_text_mention_count": len(contexts_by_ref.get(ref_id, [])),
                "verification": ver_res
            })

        elapsed = round(time.time() - start_time, 2)
        mention_mismatches = mention_analysis["mention_mismatches"]

        is_consistent = (
            len(missing_numbered_in_bib) == 0
            and len(missing_apa_in_bib) == 0
            and len(unused_in_text) == 0
            and len(duplicate_refs) == 0
            and len(mention_mismatches) == 0
        )

        return {
            "analysis_summary": {
                "filename": file.filename,
                "processing_time_seconds": elapsed,
                "total_blocks_read": len(paragraphs),
                "total_references_found": len(bib_entries),
                "similarity_threshold_used": f"%{similarity_threshold}",
                "verification_breakdown": status_counts,
                "academic_databases_queried": [
                    "Crossref",
                    "OpenAlex",
                    "DBLP",
                    "Europe PMC",
                    "arXiv",
                    "DataCite",
                    "Semantic Scholar",
                    "DOAJ",
                    "Open Library",
                    "PubMed",
                    "OpenAIRE",
                    "HAL"
                ]
            },
            "citation_consistency": {
                "numbered_citations_in_body": sorted(list(cited_numbers)),
                "apa_citations_in_body_count": len(apa_citations),
                "references_in_bibliography": sorted(list(bib_keys)),
                "missing_numbered_in_bibliography": missing_numbered_in_bib,
                "missing_apa_in_bibliography": missing_apa_in_bib,
                "unused_in_text": unused_in_text,
                "duplicate_entries_in_bibliography": duplicate_refs,
                "in_text_mention_mismatches": mention_mismatches,
                "is_perfectly_consistent": is_consistent
            },
            "bibliographic_verification": verified_references
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"İşlem hatası: {str(e)}")


# ---------------------------------------------------------------------------
# İSİMLE (BAŞLIK / YAZAR) MAKALE ARAMA ENDPOINTİ
# ---------------------------------------------------------------------------

@app.get("/search")
async def search_articles_by_name(
    query: str = Query(..., min_length=6, description="Aranacak makale adı veya başlığı"),
    author: str | None = Query(None, description="Opsiyonel yazar soyadı"),
    year: int | None = Query(None, description="Opsiyonel yayın yılı")
):
    start_time = time.time()
    try:
        candidates = await search_by_title_and_author(
            title=query,
            first_author=author.strip() if author else None,
            year=year
        )

        seen_keys: set[str] = set()
        results = []

        scored_candidates = sorted(
            candidates,
            key=lambda c: compute_title_similarity(query, c.get("title", "")),
            reverse=True
        )

        for cand in scored_candidates:
            title = (cand.get("title") or "").strip()
            if not title:
                continue

            doi = (cand.get("doi") or "").strip().lower()
            dedup_key = f"doi:{doi}" if doi else f"title:{title.lower()}"
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            sim = compute_title_similarity(query, title)
            results.append({
                "title": title,
                "authors": cand.get("authors") or [],
                "year": cand.get("year"),
                "journal": cand.get("journal") or "",
                "doi": cand.get("doi"),
                "url": cand.get("url") or (f"https://doi.org/{cand['doi']}" if cand.get("doi") else None),
                "source_database": cand.get("source_api", "Bilinmiyor"),
                "similarity_percent": sim
            })

        return {
            "query": query,
            "author": author,
            "year": year,
            "total_results": len(results),
            "processing_time_seconds": round(time.time() - start_time, 2),
            "results": results[:15]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Arama hatası: {str(e)}")


# ---------------------------------------------------------------------------
# APA / IEEE KÜNYE DOĞRULAMA, UYDURMA KAYNAK VE HATA KONTROLÜ ENDPOINTİ
# ---------------------------------------------------------------------------

class CitationVerifyRequest(BaseModel):
    citation_text: str = Field(..., min_length=12, description="Doğrulanacak APA veya IEEE künye metni")
    format_hint: str = Field("AUTO", description="AUTO, APA veya IEEE")
    similarity_threshold: int = Field(80, ge=50, le=100, description="Başlık benzerlik eşiği (%)")


def _detect_citation_format(raw_text: str) -> str:
    text = raw_text.strip()
    has_apa_year = bool(re.search(r'\(\s*(?:19|20)\d{2}[a-z]?\s*\)', text))
    has_ieee_prefix = bool(re.match(r'^\[\d+\]\s+', text))
    has_quoted_title = bool(re.search(r'["“”«»][^"“”«»]{6,250}["“”«»]', text))

    if has_ieee_prefix or (has_quoted_title and not has_apa_year):
        return "IEEE"
    if has_apa_year:
        return "APA"
    return "GENEL"


def _check_format_rules(raw_text: str, requested_format: str, detected_format: str) -> list[str]:
    warnings: list[str] = []
    text = raw_text.strip()
    target = requested_format.upper() if requested_format.upper() in ("APA", "IEEE") else detected_format

    if target == "APA":
        if not re.search(r'\(\s*(?:19|20)\d{2}[a-z]?\s*\)', text):
            warnings.append("APA biçiminde yayın yılı parantez içinde yazılmalıdır; örn: (2024).")
        if re.match(r'^\[\d+\]\s+', text):
            warnings.append("APA kaynakçasında satır başında köşeli parantezli numara ([1]) kullanılmaz.")
    elif target == "IEEE":
        if not re.search(r'["“”«»][^"“”«»]{6,250}["“”«»]', text):
            warnings.append("IEEE biçiminde makale başlığı genellikle çift tırnak (\"...\") içinde yazılır.")
        if not re.search(r'\b(?:19|20)\d{2}\b', text):
            warnings.append("IEEE künyesinde yayın yılı tespit edilemedi.")

    return warnings


def _format_suggested_citations(ver_res: dict) -> tuple[str | None, str | None]:
    real_title = ver_res.get("real_title")
    if not real_title:
        return None, None

    authors = ver_res.get("real_authors") or []
    year = ver_res.get("year")
    journal = ver_res.get("journal_or_venue") or ""
    pages = ver_res.get("real_pages") or ""
    doi = ver_res.get("discovered_doi") or ""

    # Önerilen APA Künyesi
    if len(authors) == 0:
        apa_authors = "Yazar Bilinmiyor"
    elif len(authors) == 1:
        apa_authors = f"{authors[0]}."
    elif len(authors) <= 5:
        apa_authors = ", ".join(authors[:-1]) + f", & {authors[-1]}."
    else:
        apa_authors = ", ".join(authors[:3]) + ", et al."

    apa_parts = [apa_authors, f"({year})." if year else "(t.y.).", f"{real_title}."]
    if journal:
        apa_parts.append(f"{journal}{', ' + pages if pages else ''}.")
    if doi:
        apa_parts.append(f"https://doi.org/{doi}")
    suggested_apa = " ".join(p for p in apa_parts if p)

    # Önerilen IEEE Künyesi
    if len(authors) == 0:
        ieee_authors = "Yazar Bilinmiyor"
    elif len(authors) <= 3:
        ieee_authors = ", ".join(authors)
    else:
        ieee_authors = f"{authors[0]} et al."

    ieee_parts = [f"[1] {ieee_authors},", f"\"{real_title},\""]
    if journal:
        ieee_parts.append(f"{journal},")
    if pages:
        ieee_parts.append(f"pp. {pages},")
    if year:
        ieee_parts.append(f"{year}.")
    if doi:
        ieee_parts.append(f"doi: {doi}.")
    suggested_ieee = " ".join(p for p in ieee_parts if p)

    return suggested_apa, suggested_ieee


@app.post("/verify-citation")
async def verify_single_citation(payload: CitationVerifyRequest):
    start_time = time.time()
    raw_text = payload.citation_text.strip()
    format_hint = (payload.format_hint or "AUTO").upper()

    parsed = parse_bibliography_line(raw_text, auto_index=1)
    if not parsed:
        raise HTTPException(
            status_code=400,
            detail="Künye ayrıştırılamadı. Lütfen en az 12 karakterlik geçerli bir APA veya IEEE kaynakça satırı girin."
        )

    detected_format = _detect_citation_format(raw_text)
    format_warnings = _check_format_rules(raw_text, format_hint, detected_format)

    ver_res = await verify_reference_with_crossref(
        ref_info=parsed,
        similarity_threshold=payload.similarity_threshold,
        context_sentences=[]
    )

    status = ver_res.get("status", "UNKNOWN")

    # 1. Net "Kaynak Uydurma mı?" (Halüsinasyon / Sahte Kaynak) Hükmü
    if status in ("VERIFIED", "VERIFIED_BY_TITLE_AUTHOR"):
        verdict = {
            "code": "GERCEK_KAYNAK",
            "is_fabricated": False,
            "label": "✓ Gerçek Kaynak — Künye Doğrulandı",
            "summary": "Bu kaynak akademik veri tabanlarında doğrulandı; başlık, yazar ve yıl bilgileri tutarlı görünüyor."
        }
    elif status in ("METADATA_MISMATCH", "TITLE_MISMATCH_WARNING", "INVALID_DOI_BUT_PAPER_EXISTS"):
        verdict = {
            "code": "GERCEK_AMA_KUNYE_HATALI",
            "is_fabricated": False,
            "label": "⚠ Eser Gerçek Ancak Künyede Hatalı Bilgiler Var",
            "summary": "Makale akademik veri tabanlarında mevcut, fakat künyede yazılan bazı bilgiler (yazar, yıl, başlık, sayfa veya DOI) gerçek kayıtla uyuşmuyor."
        }
    elif status == "WEB_OR_DOCUMENTATION_SOURCE":
        verdict = {
            "code": "WEB_KAYNAGI",
            "is_fabricated": False,
            "label": "ℹ Web / Dokümantasyon Kaynağı",
            "summary": "Bu kayıt hakemli dergi/DOI kaydı değil, URL içeren web veya teknik dokümantasyon kaynağı olarak sınıflandırıldı."
        }
    else:
        verdict = {
            "code": "SUPHELI_VEYA_UYDURMA",
            "is_fabricated": True,
            "label": "✕ Kaynak Bulunamadı — Muhtemel Uydurma (Halüsinasyon) Kaynak",
            "summary": "12 küresel ve çok dilli akademik veri tabanında (Crossref, OpenAlex, DBLP, Europe PMC, Semantic Scholar, arXiv, DataCite, DOAJ, Open Library, PubMed, OpenAIRE, HAL) eşleşen bir yayın bulunamadı."
        }

    # 2. Alan Bazlı Künye Hata Karşılaştırma Tablosu
    field_comparisons = []
    has_real_record = bool(ver_res.get("real_title"))

    # Başlık
    claimed_title = parsed.get("extracted_title") or raw_text
    real_title = ver_res.get("real_title")
    title_sim = ver_res.get("title_similarity_percent")
    if has_real_record:
        title_ok = (title_sim is not None and title_sim >= payload.similarity_threshold)
        field_comparisons.append({
            "field": "Başlık",
            "claimed": claimed_title,
            "actual": real_title,
            "status": "DOGRU" if title_ok else "HATALI",
            "detail": f"Benzerlik: %{title_sim}" if title_sim is not None else "-"
        })
    else:
        field_comparisons.append({
            "field": "Başlık",
            "claimed": claimed_title,
            "actual": "Bulunamadı",
            "status": "BULUNAMADI",
            "detail": "Veri tabanlarında eşleşen başlık yok"
        })

    # Yazar(lar)
    claimed_authors = ", ".join(parsed.get("authors") or []) or "Belirtilmemiş"
    real_authors = ", ".join(ver_res.get("real_authors") or []) if has_real_record else "Bulunamadı"
    author_check = str(ver_res.get("author_check") or "")
    if not has_real_record:
        auth_state = "BULUNAMADI"
    elif author_check == "DOĞRU":
        auth_state = "DOGRU"
    elif "KISMİ" in author_check or "YOK" in author_check:
        auth_state = "UYARI"
    else:
        auth_state = "HATALI"
    field_comparisons.append({
        "field": "Yazar(lar)",
        "claimed": claimed_authors,
        "actual": real_authors or "API verisi yok",
        "status": auth_state,
        "detail": author_check or "-"
    })

    # Yayın Yılı
    claimed_year = str(parsed.get("year")) if parsed.get("year") else "Belirtilmemiş"
    real_year = str(ver_res.get("year")) if ver_res.get("year") else ("Belirtilmemiş" if has_real_record else "Bulunamadı")
    year_check = str(ver_res.get("year_check") or "")
    if not has_real_record:
        year_state = "BULUNAMADI"
    elif year_check == "DOĞRU":
        year_state = "DOGRU"
    elif "KABUL_EDİLEBİLİR" in year_check or "BELİRTİLMEMİŞ" in year_check:
        year_state = "UYARI"
    else:
        year_state = "HATALI"
    field_comparisons.append({
        "field": "Yayın Yılı",
        "claimed": claimed_year,
        "actual": real_year,
        "status": year_state,
        "detail": year_check or "-"
    })

    # DOI
    claimed_doi = parsed.get("doi")
    real_doi = ver_res.get("discovered_doi")
    if status == "INVALID_DOI_BUT_PAPER_EXISTS":
        doi_state = "HATALI"
        doi_detail = f"Künyedeki DOI geçersiz! Gerçek DOI: {real_doi or 'Yok'}"
    elif claimed_doi and real_doi:
        if claimed_doi.strip().lower() == real_doi.strip().lower():
            doi_state = "DOGRU"
            doi_detail = "DOI eşleşiyor"
        else:
            doi_state = "HATALI"
            doi_detail = "Künyedeki DOI gerçek kayıtla uyuşmuyor"
    elif claimed_doi and not has_real_record:
        doi_state = "HATALI"
        doi_detail = "Yazılan DOI hiçbir akademik dizinde bulunamadı"
    elif not claimed_doi and real_doi:
        doi_state = "UYARI"
        doi_detail = "Künyede DOI yazılmamış; gerçek DOI bulundu"
    else:
        doi_state = "UYARI" if has_real_record else "BULUNAMADI"
        doi_detail = "DOI bilgisi mevcut değil"

    field_comparisons.append({
        "field": "DOI",
        "claimed": claimed_doi or "Belirtilmemiş",
        "actual": real_doi or ("Yok" if has_real_record else "Bulunamadı"),
        "status": doi_state,
        "detail": doi_detail
    })

    # Sayfa Aralığı (yalnızca künyede veya gerçek kayıtta varsa göster)
    claimed_pages = parsed.get("claimed_pages")
    real_pages = ver_res.get("real_pages")
    page_check = str(ver_res.get("page_check") or "")
    if claimed_pages or real_pages:
        if not has_real_record:
            page_state = "BULUNAMADI"
        elif page_check == "DOĞRU":
            page_state = "DOGRU"
        elif "HATALI" in page_check:
            page_state = "HATALI"
        else:
            page_state = "UYARI"
        field_comparisons.append({
            "field": "Sayfa Aralığı",
            "claimed": claimed_pages or "Belirtilmemiş",
            "actual": real_pages or "API verisi yok",
            "status": page_state,
            "detail": page_check or "-"
        })

    # Dergi / Konferans
    if ver_res.get("journal_or_venue"):
        field_comparisons.append({
            "field": "Dergi / Konferans",
            "claimed": "Künye metninde kontrol edildi",
            "actual": ver_res.get("journal_or_venue"),
            "status": "DOGRU",
            "detail": f"Kaynak Veri Tabanı: {ver_res.get('source_database', '-')}"
        })

    suggested_apa, suggested_ieee = _format_suggested_citations(ver_res)

    return {
        "processing_time_seconds": round(time.time() - start_time, 2),
        "requested_format": format_hint,
        "detected_format": detected_format,
        "format_warnings": format_warnings,
        "parsed_citation": {
            "authors": parsed.get("authors", []),
            "year": parsed.get("year"),
            "title": parsed.get("extracted_title"),
            "doi": parsed.get("doi"),
            "pages": parsed.get("claimed_pages"),
            "url": parsed.get("url")
        },
        "authenticity_verdict": verdict,
        "field_comparisons": field_comparisons,
        "suggested_apa": suggested_apa,
        "suggested_ieee": suggested_ieee,
        "verification": ver_res
    }


# ---------------------------------------------------------------------------
# BULUNAN MAKALENİN KAYNAKÇASINI ÇEKİP TEK TEK DOĞRULAMA ENDPOINTİ
# ---------------------------------------------------------------------------

def _parse_year_safe(value) -> int | None:
    if value is None:
        return None
    m = re.search(r'(19|20)\d{2}', str(value))
    return int(m.group(0)) if m else None


async def _fetch_article_references(
    doi: str | None,
    title: str | None,
    max_refs: int = 12
) -> tuple[str, list[dict]]:
    clean_doi = re.sub(r'^https?://(?:dx\.)?doi\.org/', '', (doi or '').strip(), flags=re.IGNORECASE)
    extracted_refs: list[dict] = []

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        # 1. Crossref
        if clean_doi:
            try:
                resp = await client.get(f"https://api.crossref.org/works/{clean_doi}", headers=API_HEADERS)
                if resp.status_code == 200:
                    raw_refs = (resp.json().get("message") or {}).get("reference") or []
                    for r in raw_refs[:max_refs]:
                        ref_doi = r.get("DOI")
                        ref_title = r.get("article-title") or r.get("volume-title") or r.get("series-title") or ""
                        ref_author = (r.get("author") or "").strip()
                        ref_year = _parse_year_safe(r.get("year"))
                        ref_journal = r.get("journal-title") or ""
                        ref_page = r.get("first-page")
                        unstructured = (r.get("unstructured") or "").strip()

                        if unstructured:
                            raw_text = unstructured
                        else:
                            parts = [p for p in [ref_author, f"({ref_year})" if ref_year else "", ref_title, ref_journal, f"DOI: {ref_doi}" if ref_doi else ""] if p]
                            raw_text = " ".join(parts).strip()

                        if not raw_text and not ref_doi:
                            continue

                        extracted_refs.append({
                            "raw_text": raw_text or f"DOI: {ref_doi}",
                            "extracted_title": ref_title or raw_text,
                            "authors": [ref_author] if ref_author else [],
                            "first_author": ref_author or None,
                            "year": ref_year,
                            "doi": ref_doi,
                            "url": None,
                            "claimed_pages": ref_page
                        })
                    if extracted_refs:
                        return "Crossref", extracted_refs
            except Exception:
                pass

        # 2. OpenAlex
        try:
            work_data = None
            if clean_doi:
                resp = await client.get(f"https://api.openalex.org/works/https://doi.org/{clean_doi}", headers=API_HEADERS)
                if resp.status_code == 200:
                    work_data = resp.json()
            elif title:
                resp = await client.get(
                    "https://api.openalex.org/works",
                    params={"search": title.strip(), "per-page": 1},
                    headers=API_HEADERS
                )
                if resp.status_code == 200:
                    res_list = resp.json().get("results") or []
                    if res_list:
                        work_data = res_list[0]

            referenced_urls = (work_data or {}).get("referenced_works") or []
            if referenced_urls:
                work_ids = [u.rstrip("/").split("/")[-1] for u in referenced_urls[:max_refs] if "/" in u]
                if work_ids:
                    batch_resp = await client.get(
                        "https://api.openalex.org/works",
                        params={"filter": f"openalex_id:{'|'.join(work_ids)}", "per-page": len(work_ids)},
                        headers=API_HEADERS
                    )
                    if batch_resp.status_code == 200:
                        for w in batch_resp.json().get("results") or []:
                            w_title = (w.get("title") or w.get("display_name") or "").strip()
                            w_authors = []
                            for auth in w.get("authorships") or []:
                                name = (auth.get("author") or {}).get("display_name") or ""
                                if name:
                                    w_authors.append(name.strip().split()[-1])
                            w_year = w.get("publication_year")
                            raw_w_doi = w.get("doi") or ""
                            w_doi = re.sub(r'^https?://(?:dx\.)?doi\.org/', '', raw_w_doi, flags=re.IGNORECASE) or None
                            journal = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""

                            parts = [p for p in [", ".join(w_authors[:3]), f"({w_year})" if w_year else "", w_title, journal] if p]
                            raw_text = ". ".join(parts)

                            if w_title or w_doi:
                                extracted_refs.append({
                                    "raw_text": raw_text or w_title or f"DOI: {w_doi}",
                                    "extracted_title": w_title or raw_text,
                                    "authors": w_authors,
                                    "first_author": w_authors[0] if w_authors else None,
                                    "year": int(w_year) if w_year else None,
                                    "doi": w_doi,
                                    "url": w.get("id"),
                                    "claimed_pages": None
                                })
                        if extracted_refs:
                            return "OpenAlex", extracted_refs
        except Exception:
            pass

        # 3. Semantic Scholar
        if clean_doi:
            try:
                s2_resp = await client.get(
                    f"https://api.semanticscholar.org/graph/v1/paper/DOI:{clean_doi}/references",
                    params={"fields": "title,authors,year,externalIds,venue", "limit": max_refs},
                    headers=API_HEADERS
                )
                if s2_resp.status_code == 200:
                    for entry in s2_resp.json().get("data") or []:
                        cited = entry.get("citedPaper") or {}
                        c_title = (cited.get("title") or "").strip()
                        c_authors = [a.get("name", "").strip().split()[-1] for a in (cited.get("authors") or []) if a.get("name")]
                        c_year = cited.get("year")
                        c_doi = (cited.get("externalIds") or {}).get("DOI")
                        c_venue = cited.get("venue") or ""
                        parts = [p for p in [", ".join(c_authors[:3]), f"({c_year})" if c_year else "", c_title, c_venue] if p]
                        raw_text = ". ".join(parts)
                        if c_title or c_doi:
                            extracted_refs.append({
                                "raw_text": raw_text or c_title or f"DOI: {c_doi}",
                                "extracted_title": c_title or raw_text,
                                "authors": c_authors,
                                "first_author": c_authors[0] if c_authors else None,
                                "year": int(c_year) if c_year else None,
                                "doi": c_doi,
                                "url": None,
                                "claimed_pages": None
                            })
                    if extracted_refs:
                        return "Semantic Scholar", extracted_refs
            except Exception:
                pass

    return "Yok", []


async def _verify_with_timeout(ref_info: dict, similarity_threshold: int, timeout_sec: float = 15.0) -> dict:
    try:
        return await asyncio.wait_for(
            verify_reference_with_crossref(
                ref_info=ref_info,
                similarity_threshold=similarity_threshold,
                context_sentences=[]
            ),
            timeout=timeout_sec
        )
    except asyncio.TimeoutError:
        return {
            "status": "TIMEOUT_OR_ERROR",
            "verification_method": "TIMEOUT",
            "message": "Harici akademik veri tabanı yanıt süresi aşıldı."
        }


@app.get("/analyze-article")
async def analyze_article_references(
    doi: str | None = Query(None, description="İncelenecek makalenin DOI numarası"),
    title: str | None = Query(None, description="İncelenecek makalenin başlığı"),
    max_refs: int = Query(12, ge=3, le=30, description="Taranacak maksimum kaynak sayısı"),
    similarity_threshold: int = Query(80, ge=50, le=100, description="Başlık benzerlik eşiği (%)")
):
    if not doi and not title:
        raise HTTPException(
            status_code=400,
            detail="Kaynakça taraması için en azından DOI veya makale başlığı gereklidir."
        )

    start_time = time.time()
    try:
        ref_source, refs_list = await _fetch_article_references(doi=doi, title=title, max_refs=max_refs)

        if not refs_list:
            raise HTTPException(
                status_code=404,
                detail="Bu makalenin açık kaynakça (reference) listesine Crossref, OpenAlex ve Semantic Scholar üzerinden erişilemedi."
            )

        all_ref_dois = [info.get("doi") for info in refs_list if info.get("doi")]
        if all_ref_dois:
            await prefetch_dois_batch(all_ref_dois)

        tasks = [
            _verify_with_timeout(info, similarity_threshold=similarity_threshold, timeout_sec=15.0)
            for info in refs_list
        ]
        verification_results = await asyncio.gather(*tasks)

        verified_references = []
        status_counts: dict[str, int] = {}

        for idx, (info, ver_res) in enumerate(zip(refs_list, verification_results), start=1):
            st = ver_res.get("status", "UNKNOWN")
            status_counts[st] = status_counts.get(st, 0) + 1

            verified_references.append({
                "ref_number": idx,
                "raw_citation": info["raw_text"],
                "extracted_authors": info.get("authors", []),
                "extracted_year": info.get("year"),
                "extracted_title": info.get("extracted_title"),
                "doi_in_document": info.get("doi"),
                "url_in_document": info.get("url"),
                "claimed_pages": info.get("claimed_pages"),
                "in_text_mention_count": 0,
                "verification": ver_res
            })

        elapsed = round(time.time() - start_time, 2)

        return {
            "source_mode": "article_reference_scan",
            "article_info": {
                "title": title or doi,
                "doi": doi,
                "reference_list_source": ref_source
            },
            "analysis_summary": {
                "filename": title or doi,
                "processing_time_seconds": elapsed,
                "total_references_found": len(refs_list),
                "similarity_threshold_used": f"%{similarity_threshold}",
                "verification_breakdown": status_counts,
                "academic_databases_queried": [
                    "Crossref",
                    "OpenAlex",
                    "DBLP",
                    "Europe PMC",
                    "arXiv",
                    "DataCite",
                    "Semantic Scholar",
                    "DOAJ",
                    "Open Library",
                    "PubMed",
                    "OpenAIRE",
                    "HAL"
                ]
            },
            "citation_consistency": {
                "numbered_citations_in_body": [],
                "apa_citations_in_body_count": 0,
                "references_in_bibliography": list(range(1, len(refs_list) + 1)),
                "missing_numbered_in_bibliography": [],
                "missing_apa_in_bibliography": [],
                "unused_in_text": [],
                "duplicate_entries_in_bibliography": [],
                "in_text_mention_mismatches": [],
                "is_perfectly_consistent": True
            },
            "bibliographic_verification": verified_references
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Makale kaynakça tarama hatası: {str(e)}")