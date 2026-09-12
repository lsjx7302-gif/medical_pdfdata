import hashlib
import io
import json
import os
import re
from pathlib import Path

import fitz
import pytesseract
from PIL import Image, ImageEnhance, ImageOps

from core.perf import timer


def _resolve_tesseract_cmd():
    """Locate tesseract.exe so the project runs on a fresh machine unchanged."""
    candidates = [
        os.getenv("TESSERACT_CMD"),
        r"D:\all_project\medical\Tesseract-OCR\tesseract.exe",
        r"D:\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return "tesseract"


pytesseract.pytesseract.tesseract_cmd = _resolve_tesseract_cmd()


MEDICAL_KEYWORDS = [
    "姓名", "性别", "年龄", "主诉", "入院情况", "血压", "诊断",
    "入院记录", "入院诊断", "出院诊断", "mmHg",
    "濮撳悕", "鎬у埆", "骞撮緞", "涓昏瘔", "鍏ラ櫌鎯呭喌",
    "琛€鍘", "璇婃柇", "鍏ラ櫌璁板綍", "鍏ラ櫌璇婃柇",
    "鍑洪櫌璇婃柇",
]
IDENTITY_KEYWORDS = [
    "姓名", "患者姓名", "住院号", "病案号", "病历号",
    "濮撳悕", "浣忛櫌鍙", "鐥呮鍙", "鐥呭巻鍙",
]

PDF_TEXT_CACHE_VERSION = "pdf-text-v3"
CACHE_DIR = Path("data/interim/cache/pdf_text")


def normalize_ocr_text(text):
    if not text:
        return ""
    return "".join(text.split())


def text_quality_score(text):
    if not text:
        return 0
    compact = normalize_ocr_text(text)
    chinese_count = sum(1 for c in compact if "\u4e00" <= c <= "\u9fff")
    keyword_score = sum(8 for keyword in MEDICAL_KEYWORDS if keyword in compact)
    return chinese_count + keyword_score


def file_md5(path):
    md5 = hashlib.md5()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            md5.update(block)
    return md5.hexdigest()


def _cache_path(pdf_path, file_hash):
    return CACHE_DIR / f"{Path(pdf_path).stem}_{file_hash[:12]}.json"


def _load_cached_document(pdf_path, file_hash):
    path = _cache_path(pdf_path, file_hash)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if data.get("cache_version") != PDF_TEXT_CACHE_VERSION:
        return None
    if data.get("file_hash") != file_hash:
        return None
    print("[CACHE] pdf_text hit:", path)
    return data


def _save_cached_document(pdf_path, file_hash, document):
    path = _cache_path(pdf_path, file_hash)
    payload = dict(document)
    payload["cache_version"] = PDF_TEXT_CACHE_VERSION
    payload["file_hash"] = file_hash
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def page_to_ocr_text(page):
    matrix = fitz.Matrix(3, 3)
    pix = page.get_pixmap(matrix=matrix, alpha=False)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    return pytesseract.image_to_string(img, lang="chi_sim+eng", config="--psm 6")


def need_ocr(text):
    if not text:
        return True
    compact = normalize_ocr_text(text)
    if len(compact) < 30:
        return True
    chinese_count = sum(1 for c in compact if "\u4e00" <= c <= "\u9fff")
    return chinese_count < 5


def looks_like_dynamic_bp_page(text):
    compact = normalize_ocr_text(text)
    return "动态血压" in compact or "24小时动态血压" in compact


def dynamic_bp_focus_text(page):
    """Run focused OCR over the likely dynamic-BP band on pages that need it."""
    try:
        pix = page.get_pixmap(matrix=fitz.Matrix(4, 4), alpha=False)
        image = Image.open(io.BytesIO(pix.tobytes("png")))
        width, height = image.size
        crop = image.crop((
            int(width * 0.04),
            int(height * 0.36),
            int(width * 0.96),
            int(height * 0.56),
        ))
        crop = ImageOps.grayscale(crop)
        crop = ImageEnhance.Contrast(crop).enhance(2.3)
        focused = pytesseract.image_to_string(
            crop, lang="chi_sim+eng", config="--psm 6"
        )
    except Exception as exc:
        print("[DYNAMIC BP OCR ERROR]", exc)
        return ""

    compact = normalize_ocr_text(focused)
    if not re.search(r"\d{2,3}\s*[/／]\s*\d{2,3}", compact):
        return ""
    return focused


def best_page_text(page):
    page_text = page.get_text() or ""
    page_score = text_quality_score(page_text)
    compact = normalize_ocr_text(page_text)

    if page_score >= 40 and any(keyword in compact for keyword in MEDICAL_KEYWORDS):
        selected_text = page_text
    elif not need_ocr(page_text) and page_score >= 20:
        selected_text = page_text
    else:
        try:
            ocr_text = page_to_ocr_text(page)
        except Exception as exc:
            print("[OCR ERROR]", exc)
            selected_text = page_text
        else:
            selected_text = ocr_text if text_quality_score(ocr_text) > page_score else page_text

    if looks_like_dynamic_bp_page(selected_text):
        focused_text = dynamic_bp_focus_text(page)
        if focused_text and normalize_ocr_text(focused_text) not in normalize_ocr_text(selected_text):
            selected_text = f"{selected_text}\n{focused_text}"

    return selected_text


def need_header_ocr(text):
    compact = normalize_ocr_text(text)
    return not any(keyword in compact for keyword in IDENTITY_KEYWORDS)


def header_identity_text(page):
    try:
        pix = page.get_pixmap(matrix=fitz.Matrix(5, 5), alpha=False)
        image = Image.open(io.BytesIO(pix.tobytes("png")))
        header = image.crop((0, 0, image.width, int(image.height * 0.28)))
        header = ImageOps.grayscale(header)
        header = ImageEnhance.Contrast(header).enhance(2.0)
        return pytesseract.image_to_string(
            header, lang="chi_sim+eng", config="--psm 6"
        )
    except Exception as exc:
        print("[HEADER OCR ERROR]", exc)
        return ""


def pdf_to_document(pdf_path, use_cache=True):
    pdf_path = str(pdf_path)
    file_hash = file_md5(pdf_path)
    if use_cache:
        cached = _load_cached_document(pdf_path, file_hash)
        if cached:
            return cached

    pages = []
    with fitz.open(pdf_path) as doc:
        with timer("PDF text/OCR"):
            for index, page in enumerate(doc):
                page_text = best_page_text(page)
                if index == 0 and need_header_ocr(page_text):
                    header_text = header_identity_text(page)
                    if header_text:
                        page_text = f"{header_text}\n{page_text}"
                pages.append({
                    "page": index + 1,
                    "text": page_text,
                    "text_quality": text_quality_score(page_text),
                })

    document = {
        "file_hash": file_hash,
        "pdf_path": pdf_path,
        "pages": pages,
        "full_text": "\n".join(item["text"] for item in pages).strip(),
    }
    if use_cache:
        _save_cached_document(pdf_path, file_hash, document)
    return document


def pdf_to_text(pdf_path, use_cache=True):
    return pdf_to_document(pdf_path, use_cache=use_cache).get("full_text", "")
