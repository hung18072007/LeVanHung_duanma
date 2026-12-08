from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.exceptions import ForbiddenError, NotFoundError
from core_shared.rate_limit import rate_limiter
from core_shared.storage import StorageAdapter
from modules.analytics.aggregation import _as_utc, resolve_date_window
from modules.analytics.models import AnalyticsExportJob
from modules.analytics.schemas import AnalyticsExportOut, CreateAnalyticsExportRequest
from modules.analytics.service import CreatorAnalyticsQueryService
from modules.privacy_security.crypto import (
    sign_local_media_token,
    verify_local_media_token,
)


class AnalyticsExportService:
    """Xuất báo cáo CSV cho Creator (cô lập quyền sở hữu, không PII audience, signed URL 1 giờ)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._storage = StorageAdapter()

    def _build_download_url(self, job: AnalyticsExportJob) -> str | None:
        if job.status != "READY" or job.expires_at is None:
            return None
        if _as_utc(job.expires_at) <= datetime.now(UTC):
            return None
        exp = int(_as_utc(job.expires_at).timestamp())
        sig = sign_local_media_token(
            media_id=f"an_export:{job.id}",
            variant_type=str(job.creator_id),
            expires_ts=exp,
        )
        settings = get_settings()
        base = f"{settings.api_base_url.rstrip('/')}{settings.api_prefix}"
        return f"{base}/creator/analytics/export/{job.id}/download?expires={exp}&sig={sig}"

    def _to_out(self, job: AnalyticsExportJob) -> AnalyticsExportOut:
        return AnalyticsExportOut(
            id=job.id,
            status=job.status,
            range_key=job.range_key,
            start_date=job.start_date,
            end_date=job.end_date,
            row_count=job.row_count,
            file_size_bytes=job.file_size_bytes,
            download_url=self._build_download_url(job),
            expires_at=job.expires_at,
            error_message=job.error_message,
            created_at=job.created_at,
            completed_at=job.completed_at,
        )

    async def create_export(
        self, creator_id: uuid.UUID, payload: CreateAnalyticsExportRequest
    ) -> AnalyticsExportOut:
        await rate_limiter.check(f"rl:analytics:export:{creator_id}", limit=15, window_seconds=3600)
        _, _, s_date, e_date = resolve_date_window(
            range_key=payload.range_key,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )

        export_id = generate_uuid7()
        job = AnalyticsExportJob(
            id=export_id,
            creator_id=creator_id,
            status="PROCESSING",
            range_key=payload.range_key,
            start_date=s_date,
            end_date=e_date,
        )
        self._session.add(job)
        await self._session.flush()

        # Chỉ xuất chỉ số tổng hợp nội dung do creator sở hữu; tuyệt đối không có PII người xem
        content_res = await CreatorAnalyticsQueryService(self._session).list_content(
            creator_id,
            range_key=payload.range_key,
            start_date=s_date,
            end_date=e_date,
            post_type=payload.post_type,
            sort="views",
            limit=200,
        )

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "content_id",
                "post_type",
                "title_caption",
                "published_at_utc",
                "impressions",
                "views",
                "unique_viewers",
                "watch_time_seconds",
                "avg_watch_duration_sec",
                "completion_rate",
                "rewatch_rate",
                "likes",
                "comments",
                "shares",
                "saves",
                "engagement_rate",
            ]
        )
        for item in content_res.items:
            writer.writerow(
                [
                    str(item.id),
                    item.post_type,
                    item.caption.replace("\n", " ").strip()[:120],
                    item.published_at.isoformat(),
                    item.impressions,
                    item.views,
                    item.unique_viewers,
                    item.watch_time_seconds,
                    item.avg_watch_duration_sec,
                    item.completion_rate,
                    item.rewatch_rate,
                    item.likes,
                    item.comments,
                    item.shares,
                    item.saves,
                    item.engagement_rate,
                ]
            )

        csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
        file_key = f"analytics_exports/{creator_id}/{export_id}.csv"
        if self._storage.backend == "s3":
            local_tmp = self._storage.write_local_bytes(
                self._storage.private_bucket, file_key, csv_bytes
            )
            self._storage.upload_file(
                local_file=local_tmp,
                bucket=self._storage.private_bucket,
                object_key=file_key,
                content_type="text/csv; charset=utf-8",
            )
        else:
            self._storage.write_local_bytes(self._storage.private_bucket, file_key, csv_bytes)

        now = datetime.now(UTC)
        job.status = "READY"
        job.file_key = file_key
        job.file_size_bytes = len(csv_bytes)
        job.row_count = len(content_res.items)
        job.expires_at = now + timedelta(hours=1)
        job.completed_at = now
        await self._session.commit()
        return self._to_out(job)

    async def list_exports(self, creator_id: uuid.UUID) -> list[AnalyticsExportOut]:
        rows = (
            (
                await self._session.execute(
                    select(AnalyticsExportJob)
                    .where(
                        AnalyticsExportJob.creator_id == creator_id,
                        AnalyticsExportJob.status != "DELETED",
                    )
                    .order_by(AnalyticsExportJob.created_at.desc())
                    .limit(15)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_out(r) for r in rows]

    async def download_export(
        self,
        *,
        viewer_id: uuid.UUID,
        export_id: uuid.UUID,
        expires: int,
        sig: str,
    ) -> Response:
        job = (
            await self._session.execute(
                select(AnalyticsExportJob).where(AnalyticsExportJob.id == export_id)
            )
        ).scalar_one_or_none()
        if job is None or job.status == "DELETED":
            raise NotFoundError(code="EXPORT_NOT_FOUND", message="Không tìm thấy tệp báo cáo.")
        if job.creator_id != viewer_id:
            raise ForbiddenError(
                code="FORBIDDEN_ANALYTICS_EXPORT",
                message="Bạn không được phép tải báo cáo Analytics của creator khác.",
            )
        if not verify_local_media_token(
            media_id=f"an_export:{job.id}",
            variant_type=str(job.creator_id),
            expires_ts=expires,
            signature=sig,
        ):
            raise ForbiddenError(
                code="INVALID_EXPORT_SIGNATURE",
                message="Liên kết tải báo cáo CSV đã hết hạn hoặc không hợp lệ.",
            )
        if (
            job.status != "READY"
            or not job.file_key
            or (job.expires_at and _as_utc(job.expires_at) <= datetime.now(UTC))
        ):
            raise ForbiddenError(code="EXPORT_EXPIRED", message="Báo cáo CSV đã hết hạn.")

        if self._storage.backend == "s3":
            tmp_path = self._storage.download_to_path(
                bucket=self._storage.private_bucket,
                object_key=job.file_key,
                dest=self._storage.local_path(self._storage.private_bucket, job.file_key),
            )
            data = tmp_path.read_bytes()
        else:
            if not self._storage.object_exists(self._storage.private_bucket, job.file_key):
                raise NotFoundError(
                    code="EXPORT_FILE_MISSING", message="Tệp CSV không còn tồn tại."
                )
            data = self._storage.read_local_bytes(self._storage.private_bucket, job.file_key)

        return Response(
            content=data,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="vyro-creator-analytics-{job.start_date}.csv"'
                ),
                "Cache-Control": "no-store, private",
            },
        )
