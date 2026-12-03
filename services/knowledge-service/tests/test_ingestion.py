from app.ingestion.chunks import split_pages
from app.parsers.documents import parse_document


def test_text_document_is_chunked_with_source_metadata() -> None:
    pages = parse_document(b"hello knowledge base", "text/plain")
    chunks = split_pages(pages, "policy.txt", "v1")
    assert len(chunks) == 1
    assert chunks[0].source == "policy.txt"
    assert chunks[0].text == "hello knowledge base"
