from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

# Chống Decompression Bomb / Pixel Flood
Image.MAX_IMAGE_PIXELS = 40_000_000


@dataclass(frozen=True, slots=True)
class ImageVariantOutput:
    variant_type: str
    file_path: Path
    mime_type: str
    file_size: int
    width: int
    height: int


def process_image_variants(
    *,
    src_path: Path,
    work_dir: Path,
    media_kind: str,
) -> tuple[list[ImageVariantOutput], int, int]:
    """Giải mã ảnh, chuẩn hóa EXIF, xóa 100% GPS/metadata nhạy cảm và tạo các phiên bản WebP.

    Không upscale ảnh nhỏ quá kích thước gốc và luôn giữ nguyên tỷ lệ khung hình cho ảnh bài đăng.
    """
    with Image.open(src_path) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")

        variants: list[ImageVariantOutput] = []

        if media_kind == "AVATAR":
            primary = ImageOps.fit(img, (256, 256), method=Image.Resampling.LANCZOS)
            width, height = primary.size
            primary_path = work_dir / "image.webp"
            primary.save(primary_path, format="WEBP", quality=90, method=4)
            variants.append(
                ImageVariantOutput(
                    variant_type="webp",
                    file_path=primary_path,
                    mime_type="image/webp",
                    file_size=primary_path.stat().st_size,
                    width=width,
                    height=height,
                )
            )
            thumb = ImageOps.fit(img, (128, 128), method=Image.Resampling.LANCZOS)
            thumb_path = work_dir / "thumb.webp"
            thumb.save(thumb_path, format="WEBP", quality=82, method=4)
            variants.append(
                ImageVariantOutput(
                    variant_type="thumbnail",
                    file_path=thumb_path,
                    mime_type="image/webp",
                    file_size=thumb_path.stat().st_size,
                    width=thumb.width,
                    height=thumb.height,
                )
            )
            return variants, width, height

        if media_kind == "COVER":
            primary = ImageOps.fit(img, (1500, 500), method=Image.Resampling.LANCZOS)
            width, height = primary.size
            primary_path = work_dir / "image.webp"
            primary.save(primary_path, format="WEBP", quality=90, method=4)
            variants.append(
                ImageVariantOutput(
                    variant_type="webp",
                    file_path=primary_path,
                    mime_type="image/webp",
                    file_size=primary_path.stat().st_size,
                    width=width,
                    height=height,
                )
            )
            thumb = primary.copy()
            thumb.thumbnail((480, 480), Image.Resampling.LANCZOS)
            thumb_path = work_dir / "thumb.webp"
            thumb.save(thumb_path, format="WEBP", quality=82, method=4)
            variants.append(
                ImageVariantOutput(
                    variant_type="thumbnail",
                    file_path=thumb_path,
                    mime_type="image/webp",
                    file_size=thumb_path.stat().st_size,
                    width=thumb.width,
                    height=thumb.height,
                )
            )
            return variants, width, height

        # Standard feed/detail image: cap at 2048px, never upscale smaller sources
        large = img.copy()
        if max(large.size) > 2048:
            large.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
        width, height = large.size
        large_path = work_dir / "image.webp"
        large.save(large_path, format="WEBP", quality=90, method=4)
        variants.append(
            ImageVariantOutput(
                variant_type="large",
                file_path=large_path,
                mime_type="image/webp",
                file_size=large_path.stat().st_size,
                width=width,
                height=height,
            )
        )

        # Responsive variants (thumbnail 480, medium/feed 720, small 320 when source permits)
        specs = [("thumbnail", 480, 82), ("small", 320, 80)]
        if max(width, height) > 720:
            specs.append(("medium", 720, 86))

        for vtype, max_dim, qual in specs:
            resized = large.copy()
            if max(resized.size) > max_dim:
                resized.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            out_path = work_dir / f"{vtype}.webp"
            resized.save(out_path, format="WEBP", quality=qual, method=4)
            variants.append(
                ImageVariantOutput(
                    variant_type=vtype,
                    file_path=out_path,
                    mime_type="image/webp",
                    file_size=out_path.stat().st_size,
                    width=resized.width,
                    height=resized.height,
                )
            )

        return variants, width, height
