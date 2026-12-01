from dataclasses import dataclass

import boto3
from botocore.client import BaseClient
from botocore.config import Config

from core_shared.config import get_settings


@dataclass(frozen=True, slots=True)
class PresignedUrlResult:
    url: str
    expires_in: int


class S3StorageAdapter:
    """Adapter tương thích S3 cho MinIO (Local) và Cloudflare R2 (Production)."""

    def __init__(self) -> None:
        settings = get_settings()
        self.quarantine_bucket = settings.s3_quarantine_bucket
        self.public_bucket = settings.s3_public_bucket
        self.cdn_public_base_url = settings.cdn_public_base_url.rstrip("/")
        self._client: BaseClient = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def create_presigned_put_url(
        self,
        *,
        bucket: str,
        object_key: str,
        content_type: str,
        expires_in: int = 3600,
    ) -> PresignedUrlResult:
        url = self._client.generate_presigned_url(
            ClientMethod="put_object",
            Params={"Bucket": bucket, "Key": object_key, "ContentType": content_type},
            ExpiresIn=expires_in,
        )
        return PresignedUrlResult(url=url, expires_in=expires_in)

    def build_public_cdn_url(self, object_key: str) -> str:
        clean_key = object_key.lstrip("/")
        return f"{self.cdn_public_base_url}/{clean_key}"
