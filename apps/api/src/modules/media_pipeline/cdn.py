from dataclasses import dataclass

from core_shared.storage import StorageAdapter
from modules.media_pipeline.models import MediaAsset, MediaVariant


@dataclass(frozen=True, slots=True)
class DeliveryDescriptor:
    url: str
    cache_control: str
    is_signed: bool
    expires_in: int | None = None


class CDNDeliveryService:
    """Phân phối URL media qua CDN công khai hoặc signed URL ngắn hạn cho media riêng tư."""

    PUBLIC_IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
    PRIVATE_NO_STORE_CACHE = "private, no-store, max-age=0"

    def __init__(self, storage: StorageAdapter | None = None) -> None:
        self._storage = storage or StorageAdapter()

    def build_variant_delivery(
        self,
        *,
        asset: MediaAsset,
        variant: MediaVariant | None = None,
        fallback_key: str | None = None,
    ) -> DeliveryDescriptor | None:
        key = variant.storage_key if variant is not None else fallback_key
        v_type = variant.variant_type if variant is not None else "ORIGINAL"
        if asset.visibility == "PRIVATE":
            if not key:
                return None
            signed = self._storage.generate_presigned_download_url(
                bucket=self._storage.private_bucket,
                object_key=key,
                expires_in=300,
                media_id=str(asset.id),
                variant_type=v_type,
            )
            return DeliveryDescriptor(
                url=signed.url,
                cache_control=self.PRIVATE_NO_STORE_CACHE,
                is_signed=True,
                expires_in=signed.expires_in,
            )

        if key:
            return DeliveryDescriptor(
                url=self._storage.build_public_cdn_url(key),
                cache_control=self.PUBLIC_IMMUTABLE_CACHE,
                is_signed=False,
            )

        direct = asset.hls_manifest_url or asset.public_url or asset.mp4_fallback_url
        if not direct:
            return None
        return DeliveryDescriptor(
            url=direct,
            cache_control=self.PUBLIC_IMMUTABLE_CACHE,
            is_signed=False,
        )
