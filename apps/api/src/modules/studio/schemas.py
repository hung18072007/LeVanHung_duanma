import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class KeyframeItem(BaseModel):
    time_ms: int = Field(ge=0)
    x: float = 0.0
    y: float = 0.0
    scale: float = Field(default=1.0, ge=0.1, le=5.0)
    rotation: float = 0.0
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)


class VideoClipNode(BaseModel):
    clip_id: str = Field(min_length=1, max_length=64)
    source_media_id: uuid.UUID | None = None
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    trim_in_ms: int = Field(ge=0, default=0)
    trim_out_ms: int | None = Field(default=None, ge=0)
    speed: float = Field(default=1.0, ge=0.25, le=4.0)
    volume: float = Field(default=1.0, ge=0.0, le=2.0)
    mute_original: bool = False
    transition: Literal["none", "fade", "slide", "zoom", "whip"] = "none"
    filter_preset: str = "none"
    z_index: int = Field(default=0, ge=0, le=20)
    keyframes: list[KeyframeItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_bounds(self) -> "VideoClipNode":
        if self.end_ms <= self.start_ms:
            raise ValueError("end_ms phải lớn hơn start_ms.")
        return self


class AudioClipNode(BaseModel):
    clip_id: str = Field(min_length=1, max_length=64)
    source_media_id: uuid.UUID | None = None
    title: str = "Âm thanh"
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    volume: float = Field(default=0.8, ge=0.0, le=2.0)
    is_detached: bool = False


class OverlayNode(BaseModel):
    overlay_id: str = Field(min_length=1, max_length=64)
    kind: Literal["TEXT", "STICKER", "SUBTITLE"]
    content: str = Field(min_length=1, max_length=500)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    x: float = Field(default=0.5, ge=0.0, le=1.0)
    y: float = Field(default=0.5, ge=0.0, le=1.0)
    color: str = "#FFFFFF"
    font_size: int = Field(default=28, ge=10, le=120)
    z_index: int = Field(default=5, ge=0, le=50)


class ProjectGraphPayload(BaseModel):
    """Schema NLE đa lớp cho Video Editor, Photo Editor & Camera Draft."""

    tracks_video: list[VideoClipNode] = Field(default_factory=list, max_length=30)
    tracks_audio: list[AudioClipNode] = Field(default_factory=list, max_length=10)
    overlays: list[OverlayNode] = Field(default_factory=list, max_length=50)
    filter_preset: str = "none"
    photo_adjustments: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_total_duration(self) -> "ProjectGraphPayload":
        max_end = max(
            [c.end_ms for c in self.tracks_video] + [o.end_ms for o in self.overlays] + [0]
        )
        if max_end > 180_000:
            raise ValueError("Tổng thời lượng project không được vượt quá 180 giây (180000ms).")
        return self


class CreateEditorProjectRequest(BaseModel):
    project_type: Literal["PHOTO", "VIDEO", "CAMERA_DRAFT"]
    title: str = Field(default="Bản nháp", min_length=1, max_length=120)
    aspect_ratio: Literal["9:16", "3:4", "1:1", "16:9"] = "9:16"
    template_id: uuid.UUID | None = None
    timeline_json: ProjectGraphPayload


class UpdateEditorProjectRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    aspect_ratio: Literal["9:16", "3:4", "1:1", "16:9"] | None = None
    timeline_json: ProjectGraphPayload | None = None


class EditorProjectOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    project_type: str
    title: str
    aspect_ratio: str
    timeline_json: dict[str, Any]
    template_id: uuid.UUID | None = None
    render_status: str
    rendered_media_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class VideoTemplateOut(BaseModel):
    id: uuid.UUID
    title: str
    category: str
    slot_count: int
    duration_ms: int
    template_graph_json: dict[str, Any]
    usage_count: int


class RenderProjectOut(BaseModel):
    project_id: uuid.UUID
    render_status: str
    output_media_id: uuid.UUID
