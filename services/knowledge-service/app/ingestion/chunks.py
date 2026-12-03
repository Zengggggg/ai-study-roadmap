import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Chunk:
    id: str
    text: str
    source: str
    page: int
    version: str
    extraction: str


def split_pages(pages: list[tuple[int, str, str]], source: str, version: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page, raw, extraction in pages:
        text = re.sub(r"[ \t]+", " ", raw).strip()
        start = 0
        position = 0
        while start < len(text):
            end = min(start + 1600, len(text))
            if end < len(text):
                boundary = max(text.rfind("\n", start, end), text.rfind(". ", start, end))
                if boundary > start + 800:
                    end = boundary + 1
            value = text[start:end].strip()
            if value:
                position += 1
                chunk_id = hashlib.sha256(
                    f"{source}:{version}:{page}:{position}:{value}".encode()
                ).hexdigest()[:20]
                chunks.append(Chunk(chunk_id, value, source, page, version, extraction))
            if end >= len(text):
                break
            start = max(end - 220, start + 1)
    return chunks
