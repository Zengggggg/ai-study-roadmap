from functools import lru_cache
from io import BytesIO

from pypdf import PdfReader


@lru_cache(maxsize=1)
def ocr_engine():
    try:
        from rapidocr_onnxruntime import RapidOCR

        return RapidOCR()
    except ImportError:
        return None


def ocr_page(content: bytes, page_index: int) -> str:
    engine = ocr_engine()
    if engine is None:
        return ""
    try:
        import numpy as np
        import pymupdf

        document = pymupdf.open(stream=content, filetype="pdf")
        page = document[page_index]
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
        image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
            pixmap.height, pixmap.width, pixmap.n
        )
        result, _ = engine(image)
        document.close()
        return "\n".join(str(line[1]) for line in (result or []) if len(line) > 1)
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
