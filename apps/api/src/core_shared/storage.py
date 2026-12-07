import contextlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import boto3
from botocore.client import BaseClient
from botocore.config import Config
from botocore.exceptions import ClientError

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
        self.private_bucket = settings.s3_private_bucket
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
            (self._local_root / self.private_bucket).mkdir(parents=True, exist_ok=True)

    def bucket_for_visibility(self, visibility: str) -> str:
        return self.private_bucket if visibility == "PRIVATE" else self.public_bucket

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

    def object_exists(self, bucket: str, object_key: str) -> bool:
        if self.backend == "s3" and self._s3_client is not None:
            try:
                self._s3_client.head_object(Bucket=bucket, Key=object_key)
                return True
            except ClientError:
                return False
        path = self.local_path(bucket, object_key)
        return path.exists() and path.is_file()

    def get_object_size(self, bucket: str, object_key: str) -> int | None:
        if self.backend == "s3" and self._s3_client is not None:
            try:
                head = self._s3_client.head_object(Bucket=bucket, Key=object_key)
                return int(head.get("ContentLength", 0))
            except ClientError:
                return None
        path = self.local_path(bucket, object_key)
        return path.stat().st_size if path.exists() and path.is_file() else None

    def delete_object(self, bucket: str, object_key: str) -> None:
        if self.backend == "s3" and self._s3_client is not None:
            self._s3_client.delete_object(Bucket=bucket, Key=object_key)
            return
        path = self.local_path(bucket, object_key)
        if path.exists():
            path.unlink()

    def upload_file(
        self,
        *,
        local_file: Path,
        bucket: str,
        object_key: str,
        content_type: str,
        cache_control: str | None = None,
    ) -> None:
        if self.backend == "s3" and self._s3_client is not None:
            extra: dict[str, str] = {"ContentType": content_type}
            if cache_control:
                extra["CacheControl"] = cache_control
            self._s3_client.upload_file(
                str(local_file),
                bucket,
                object_key,
                ExtraArgs=extra,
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

    def generate_presigned_upload_url(
        self,
        *,
        media_id: str,
        bucket: str,
        object_key: str,
        content_type: str,
        expires_in: int = 900,
    ) -> PresignedUrlResult:
        if self.backend == "s3" and self._s3_client is not None:
            url = self._s3_client.generate_presigned_url(
                ClientMethod="put_object",
                Params={"Bucket": bucket, "Key": object_key, "ContentType": content_type},
                ExpiresIn=expires_in,
            )
            return PresignedUrlResult(url=url, expires_in=expires_in)
        settings = get_settings()
        local_url = (
            f"{settings.api_base_url.rstrip('/')}{settings.api_prefix}"
            f"/media/uploads/{media_id}/chunks/1"
        )
        return PresignedUrlResult(url=local_url, expires_in=expires_in)

    def generate_presigned_download_url(
        self,
        *,
        bucket: str,
        object_key: str,
        expires_in: int = 300,
        media_id: str | None = None,
        variant_type: str | None = None,
    ) -> PresignedUrlResult:
        if self.backend == "s3" and self._s3_client is not None:
            url = self._s3_client.generate_presigned_url(
                ClientMethod="get_object",
                Params={"Bucket": bucket, "Key": object_key},
                ExpiresIn=expires_in,
            )
            return PresignedUrlResult(url=url, expires_in=expires_in)
        if bucket == self.private_bucket and media_id and variant_type:
            import time

            from modules.privacy_security.crypto import sign_local_media_token

            settings = get_settings()
            exp_ts = int(time.time()) + expires_in
            sig = sign_local_media_token(
                media_id=media_id, variant_type=variant_type, expires_ts=exp_ts
            )
            url = (
                f"{settings.api_base_url.rstrip('/')}{settings.api_prefix}"
                f"/media/{media_id}/private/{variant_type}?expires={exp_ts}&sig={sig}"
            )
            return PresignedUrlResult(url=url, expires_in=expires_in)
        return PresignedUrlResult(url=self.build_public_cdn_url(object_key), expires_in=expires_in)

    def create_multipart_upload(self, *, bucket: str, object_key: str, content_type: str) -> str:
        if self.backend == "s3" and self._s3_client is not None:
            res = self._s3_client.create_multipart_upload(
                Bucket=bucket,
                Key=object_key,
                ContentType=content_type,
            )
            return str(res["UploadId"])
        return f"local_mpu_{object_key.replace('/', '_')}"

    def abort_multipart_upload(self, *, bucket: str, object_key: str, upload_id: str) -> None:
        if self.backend == "s3" and self._s3_client is not None and upload_id:
            with contextlib.suppress(ClientError):
                self._s3_client.abort_multipart_upload(
                    Bucket=bucket, Key=object_key, UploadId=upload_id
                )
            return
        # Clean up staged local chunk files
        target = self.local_path(bucket, object_key)
        prefix = f"{target.name}.part."
        if target.parent.exists():
            for child in target.parent.iterdir():
                if child.name.startswith(prefix):
                    child.unlink(missing_ok=True)
        if target.exists():
            target.unlink(missing_ok=True)

    def list_parts(self, *, bucket: str, object_key: str, upload_id: str) -> list[int]:
        if self.backend == "s3" and self._s3_client is not None and upload_id:
            try:
                res = self._s3_client.list_parts(Bucket=bucket, Key=object_key, UploadId=upload_id)
                return sorted(int(p["PartNumber"]) for p in res.get("Parts", []))
            except ClientError:
                return []
        target = self.local_path(bucket, object_key)
        prefix = f"{target.name}.part."
        parts: list[int] = []
        if target.parent.exists():
            for child in target.parent.iterdir():
                m = re.match(rf"^{re.escape(prefix)}(\d+)$", child.name)
                if m:
                    parts.append(int(m.group(1)))
        return sorted(parts)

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
