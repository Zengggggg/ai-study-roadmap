from enum import StrEnum


class IngestionStatus(StrEnum):
    QUEUED = "queued"
    READY = "ready"
    FAILED = "failed"
