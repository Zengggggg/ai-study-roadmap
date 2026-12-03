from functools import lru_cache
from io import BytesIO

from pypdf import PdfReader


@lru_cache(maxsize=1)
def ocr_engine():
    try:
        from rapidocr import RapidOCR

        return RapidOCR()
    except ImportError:
        return None


def ocr_page(content: bytes, page_index: int) -> str:
    engine = ocr_engine()
    if engine is None:
        return ""
    try:
        import pymupdf

        with pymupdf.open(stream=content, filetype="pdf") as document:
            page = document[page_index]
            image = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).tobytes("png")
        return "\n".join(engine(image).txts or ())
    except (ImportError, ValueError, RuntimeError):
        return ""


def parse_document(content: bytes, content_type: str) -> list[tuple[int, str, str]]:
    if content_type != "application/pdf":
        return [(1, content.decode("utf-8", errors="ignore"), "text")]
    reader = PdfReader(BytesIO(content))
    pages: list[tuple[int, str, str]] = []
    for number, page in enumerate(reader.pages, 1):
        text = (page.extract_text() or "").replace("\x00", " ").strip()
        extraction = "text"
        if len(text.split()) < 8:
            ocr_text = ocr_page(content, number - 1).strip()
            if len(ocr_text) > len(text):
                text, extraction = ocr_text, "ocr"
        pages.append((number, text, extraction))
    return pages
