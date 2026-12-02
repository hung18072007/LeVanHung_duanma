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
    track_id: str = Field(default="video-1", max_length=40)
    kind: Literal["VIDEO", "IMAGE"] = "VIDEO"
    title: str = Field(default="Clip", max_length=160)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    trim_in_ms: int = Field(ge=0, default=0)
    trim_out_ms: int | None = Field(default=None, ge=0)
    source_duration_ms: int | None = Field(default=None, ge=0)
    speed: float = Field(default=1.0, ge=0.25, le=4.0)
    volume: float = Field(default=1.0, ge=0.0, le=2.0)
    mute_original: bool = False
    x: float = Field(default=0.0, ge=-2.0, le=2.0)
    y: float = Field(default=0.0, ge=-2.0, le=2.0)
    scale: float = Field(default=1.0, ge=0.1, le=5.0)
    rotation: float = Field(default=0.0, ge=-360.0, le=360.0)
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    flip_h: bool = False
    flip_v: bool = False
    fit_mode: Literal["fit", "fill"] = "fit"
    crop_json: dict[str, float] = Field(default_factory=dict)
    color_adjustments: dict[str, float] = Field(default_factory=dict)
    filter_preset: str = "original"
    filter_intensity: int = Field(default=100, ge=0, le=100)
    effects: list[str] = Field(default_factory=list, max_length=10)
    transition: Literal[
        "none", "fade", "dissolve", "slide", "slide_left", "slide_right", "zoom", "wipe", "whip"
    ] = "none"
    transition_out: Literal[
        "none", "fade", "dissolve", "slide", "slide_left", "slide_right", "zoom", "wipe", "whip"
    ] = "none"
    transition_duration_ms: int = Field(default=400, ge=100, le=3000)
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
    track_id: str = Field(default="audio-1", max_length=40)
    title: str = Field(default="Âm thanh", max_length=160)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    trim_in_ms: int = Field(ge=0, default=0)
    trim_out_ms: int | None = Field(default=None, ge=0)
    volume: float = Field(default=0.8, ge=0.0, le=2.0)
    fade_in_ms: int = Field(default=0, ge=0, le=10_000)
    fade_out_ms: int = Field(default=0, ge=0, le=10_000)
    muted: bool = False
    is_detached: bool = False


class OverlayNode(BaseModel):
    overlay_id: str = Field(min_length=1, max_length=64)
    track_id: str = Field(default="overlay-1", max_length=40)
    kind: Literal["TEXT", "STICKER", "SUBTITLE", "EFFECT"]
    content: str = Field(min_length=1, max_length=500)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    x: float = Field(default=0.5, ge=0.0, le=1.0)
    y: float = Field(default=0.5, ge=0.0, le=1.0)
    scale: float = Field(default=1.0, ge=0.2, le=4.0)
    rotation: float = Field(default=0.0, ge=-360.0, le=360.0)
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    color: str = "#FFFFFF"
    bg_color: str = "transparent"
    font_family: str = "sans-serif"
    font_size: int = Field(default=28, ge=10, le=120)
    font_weight: int = Field(default=700, ge=100, le=900)
    text_align: Literal["left", "center", "right"] = "center"
    letter_spacing: float = Field(default=0.0, ge=-5.0, le=20.0)
    line_height: float = Field(default=1.25, ge=0.8, le=3.0)
    shadow: bool = True
    outline: bool = False
    preset: str = "modern"
    animation: str = "none"
    animation_duration_ms: int = Field(default=350, ge=0, le=3000)
    z_index: int = Field(default=5, ge=0, le=50)


class ProjectGraphPayload(BaseModel):
    """Schema NLE đa lớp cho Video Editor, Photo Editor & Camera Draft."""

    tracks_video: list[VideoClipNode] = Field(default_factory=list, max_length=30)
    tracks_overlay: list[VideoClipNode] = Field(default_factory=list, max_length=20)
    tracks_audio: list[AudioClipNode] = Field(default_factory=list, max_length=15)
    overlays: list[OverlayNode] = Field(default_factory=list, max_length=80)
    effects_track: list[dict[str, Any]] = Field(default_factory=list, max_length=30)
    filter_preset: str = "none"
    photo_adjustments: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_total_duration(self) -> "ProjectGraphPayload":
        max_end = max(
            [c.end_ms for c in self.tracks_video]
            + [c.end_ms for c in self.tracks_overlay]
            + [a.end_ms for a in self.tracks_audio]
            + [o.end_ms for o in self.overlays]
            + [0]
        )
        if max_end > 180_000:
            raise ValueError("Tổng thời lượng project không được vượt quá 180 giây (180000ms).")
        return self


ASPECT_RATIO_LITERAL = Literal["9:16", "16:9", "1:1", "4:5", "3:4", "custom"]


class CreateEditorProjectRequest(BaseModel):
    project_type: Literal["PHOTO", "VIDEO", "CAMERA_DRAFT"] = "VIDEO"
    title: str = Field(default="Bản nháp Video", min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    aspect_ratio: ASPECT_RATIO_LITERAL = "9:16"
    canvas_width: int = Field(default=1080, ge=320, le=3840)
    canvas_height: int = Field(default=1920, ge=320, le=3840)
    fps: Literal[24, 30, 60] = 30
    template_id: uuid.UUID | None = None
    timeline_json: ProjectGraphPayload = Field(default_factory=ProjectGraphPayload)


class UpdateEditorProjectRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    aspect_ratio: ASPECT_RATIO_LITERAL | None = None
    canvas_width: int | None = Field(default=None, ge=320, le=3840)
    canvas_height: int | None = Field(default=None, ge=320, le=3840)
    fps: Literal[24, 30, 60] | None = None
    timeline_json: ProjectGraphPayload | None = None


class EditorProjectOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    project_type: str
    title: str
    description: str | None = None
    canvas_width: int
    canvas_height: int
    fps: int
    aspect_ratio: str
    duration_ms: int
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


class AttachProjectAssetRequest(BaseModel):
    media_id: uuid.UUID
    asset_type: Literal["VIDEO", "IMAGE", "AUDIO"] = "VIDEO"
    title: str | None = Field(default=None, max_length=255)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class VideoProjectAssetOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    media_id: uuid.UUID
    asset_type: str
    title: str
    metadata_json: dict[str, Any]
    public_url: str | None = None
    thumbnail_url: str | None = None
    media_status: str | None = None
    created_at: datetime


class CreateVideoExportRequest(BaseModel):
    resolution: Literal["720p", "1080p"] = "1080p"
    fps: Literal[30, 60] = 30
    quality: Literal["standard", "high"] = "high"
    aspect_ratio: ASPECT_RATIO_LITERAL | None = None
    filename: str = Field(default="vyro_export.mp4", min_length=1, max_length=120)
    output_format: Literal["mp4"] = "mp4"


class VideoExportOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    user_id: uuid.UUID
    status: str
    progress: int
    output_media_id: uuid.UUID | None = None
    output_format: str
    resolution: str
    fps: int
    quality: str
    aspect_ratio: str
    filename: str
    output_url: str | None = None
    thumbnail_url: str | None = None
    error_message: str | None = None
    ffmpeg_available: bool = False
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
