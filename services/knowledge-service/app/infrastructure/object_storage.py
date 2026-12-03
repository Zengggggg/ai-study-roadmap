from io import BytesIO
from urllib.parse import urlparse

from minio import Minio
from minio.credentials import IamAwsProvider

from app.core.config import get_settings


def client() -> Minio:
    settings = get_settings()
    endpoint = urlparse(settings.object_storage_endpoint)
    address = endpoint.netloc or endpoint.path
    secure = endpoint.scheme == "https"
    if settings.object_storage_use_task_role:
        return Minio(address, secure=secure, credentials=IamAwsProvider())
    return Minio(
        address,
        access_key=settings.object_storage_access_key,
        secret_key=settings.object_storage_secret_key,
        secure=secure,
    )


def put(key: str, content: bytes, content_type: str) -> None:
    settings = get_settings()
    client().put_object(
        settings.object_storage_bucket,
        key,
        BytesIO(content),
        length=len(content),
        content_type=content_type,
    )


def get(key: str) -> bytes:
    response = client().get_object(get_settings().object_storage_bucket, key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()
