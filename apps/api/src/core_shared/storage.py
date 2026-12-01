from dataclasses import dataclass
from pathlib import Path
from typing import Any

import boto3
from botocore.client import BaseClient
from botocore.config import Config

from core_shared.config import get_settings


@dataclass(frozen=True, slots=True)
class PresignedUrlResult:
    url: str
    expires_in: int


class StorageAdapter:
    """Adapter lưu trữ thống nhất hỗ trợ S3 (MinIO/Cloudflare R2) và Local Storage khi dev."""

    def __init__(self) -> None:
        settings = get_settings()
        self.backend = settings.storage_backend
        self.quarantine_bucket = settings.s3_quarantine_bucket
        self.public_bucket = settings.s3_public_bucket
        self.cdn_public_base_url = settings.cdn_public_base_url.rstrip("/")
        self._local_root = Path(settings.local_storage_dir).resolve()
        self._s3_client: BaseClient | None = None

        if self.backend == "s3":
            self._s3_client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
                region_name=settings.s3_region,
                config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            )
        else:
            (self._local_root / self.quarantine_bucket).mkdir(parents=True, exist_ok=True)
            (self._local_root / self.public_bucket).mkdir(parents=True, exist_ok=True)

    def local_path(self, bucket: str, object_key: str) -> Path:
        clean_key = object_key.lstrip("/").replace("..", "")
        target = (self._local_root / bucket / clean_key).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def write_local_bytes(self, bucket: str, object_key: str, data: bytes) -> Path:
        path = self.local_path(bucket, object_key)
        path.write_bytes(data)
        return path

    def read_local_bytes(self, bucket: str, object_key: str) -> bytes:
        return self.local_path(bucket, object_key).read_bytes()

    def delete_object(self, bucket: str, object_key: str) -> None:
        if self.backend == "s3" and self._s3_client is not None:
            self._s3_client.delete_object(Bucket=bucket, Key=object_key)
            return
        path = self.local_path(bucket, object_key)
        if path.exists():
            path.unlink()

    def upload_file(
        self, *, local_file: Path, bucket: str, object_key: str, content_type: str
    ) -> None:
        if self.backend == "s3" and self._s3_client is not None:
            self._s3_client.upload_file(
                str(local_file),
                bucket,
                object_key,
                ExtraArgs={"ContentType": content_type},
            )
            return
        dest = self.local_path(bucket, object_key)
        if local_file.resolve() != dest.resolve():
            dest.write_bytes(local_file.read_bytes())

    def download_to_path(self, *, bucket: str, object_key: str, dest: Path) -> Path:
        if self.backend == "s3" and self._s3_client is not None:
            dest.parent.mkdir(parents=True, exist_ok=True)
            self._s3_client.download_file(bucket, object_key, str(dest))
            return dest
        src = self.local_path(bucket, object_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src.read_bytes())
        return dest

    def create_multipart_upload(self, *, bucket: str, object_key: str, content_type: str) -> str:
        if self.backend == "s3" and self._s3_client is not None:
            res = self._s3_client.create_multipart_upload(
                Bucket=bucket,
                Key=object_key,
                ContentType=content_type,
            )
            return str(res["UploadId"])
        return f"local_mpu_{object_key.replace('/', '_')}"

    def create_presigned_part_url(
        self,
        *,
        media_id: str,
        bucket: str,
        object_key: str,
        upload_id: str,
        part_number: int,
        expires_in: int = 3600,
    ) -> PresignedUrlResult:
        if self.backend == "s3" and self._s3_client is not None:
            url = self._s3_client.generate_presigned_url(
                ClientMethod="upload_part",
                Params={
                    "Bucket": bucket,
                    "Key": object_key,
                    "UploadId": upload_id,
                    "PartNumber": part_number,
                },
                ExpiresIn=expires_in,
            )
            return PresignedUrlResult(url=url, expires_in=expires_in)

        settings = get_settings()
        local_url = (
            f"{settings.api_base_url.rstrip('/')}{settings.api_prefix}"
            f"/media/uploads/{media_id}/chunks/{part_number}"
        )
        return PresignedUrlResult(url=local_url, expires_in=expires_in)

    def complete_multipart_upload(
        self,
        *,
        bucket: str,
        object_key: str,
        upload_id: str,
        parts: list[dict[str, Any]],
    ) -> None:
        if self.backend == "s3" and self._s3_client is not None:
            self._s3_client.complete_multipart_upload(
                Bucket=bucket,
                Key=object_key,
                UploadId=upload_id,
                MultipartUpload={"Parts": parts},
            )
            return

        # Ghép các chunk cục bộ theo thứ tự part_number vào quarantine file
        dest = self.local_path(bucket, object_key)
        with dest.open("wb") as out_f:
            for part in sorted(parts, key=lambda item: int(item["PartNumber"])):
                part_num = int(part["PartNumber"])
                chunk_path = self.local_path(bucket, f"{object_key}.part.{part_num}")
                out_f.write(chunk_path.read_bytes())
                chunk_path.unlink(missing_ok=True)

    def build_public_cdn_url(self, object_key: str) -> str:
        clean_key = object_key.lstrip("/")
        return f"{self.cdn_public_base_url}/{clean_key}"
