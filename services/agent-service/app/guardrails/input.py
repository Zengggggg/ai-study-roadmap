from app.core.exceptions import UnsafeInputError


def validate(content: str) -> str:
    content = content.strip()
    if not content or len(content) > 50_000:
        raise UnsafeInputError("message length is invalid")
    return content
