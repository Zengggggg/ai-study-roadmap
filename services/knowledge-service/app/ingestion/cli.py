import argparse
import hashlib
import json
from pathlib import Path

from app.ingestion.chunks import split_pages
from app.parsers.documents import parse_document
from app.retrieval.qdrant import upsert


def main() -> None:
    parser = argparse.ArgumentParser(description="Index local documents into Knowledge Qdrant")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--tenant-id", required=True)
    args = parser.parse_args()
    documents = 0
    chunks_count = 0
    for path in sorted(args.source.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".pdf", ".txt", ".md"}:
            continue
        raw = path.read_bytes()
        content_type = "application/pdf" if path.suffix.lower() == ".pdf" else "text/plain"
        version = hashlib.sha256(raw).hexdigest()
        chunks = split_pages(
            parse_document(raw, content_type),
            path.relative_to(args.source).as_posix(),
            version,
        )
        upsert(chunks, args.tenant_id)
        documents += 1
        chunks_count += len(chunks)
    print(json.dumps({"documents": documents, "chunks": chunks_count}, indent=2))


if __name__ == "__main__":
    main()
