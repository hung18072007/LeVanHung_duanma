from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from core_shared.exceptions import ForbiddenError, ValidationAppError


class ToolDefinition(BaseModel):
    name: str
    description: str
    required_roles: tuple[str, ...] = ()
    mutating: bool = False
    requires_hitl_confirmation: bool = False
    timeout_seconds: int = 25


class GenerateIdeasInput(BaseModel):
    topic: str = Field(min_length=2, max_length=500)
    platform: str = Field(
        default="tiktok", pattern="^(tiktok|instagram_reels|youtube_shorts|facebook_reels)$"
    )
    count: int = Field(default=5, ge=1, le=10)


class GenerateScriptInput(BaseModel):
    topic: str = Field(min_length=2, max_length=500)
    industry: str = Field(default="Sáng tạo nội dung", max_length=120)
    audience: str = Field(default="Giới trẻ 18–30", max_length=120)
    duration_sec: int = Field(default=45, ge=15, le=180)
    style: str = Field(default="Năng động", max_length=80)
    goal: str = Field(default="Tăng nhận diện & tương tác", max_length=120)
    language: str = Field(default="vi", max_length=20)


class GenerateCaptionInput(BaseModel):
    topic: str = Field(min_length=2, max_length=800)
    caption_type: str = Field(
        default="short",
        pattern="^(short|long|storytelling|promotional|educational|funny|emotional)$",
    )
    tone: str = Field(
        default="friendly",
        pattern="^(friendly|professional|funny|inspirational|minimal|persuasive)$",
    )


class GenerateHashtagsInput(BaseModel):
    topic: str = Field(min_length=2, max_length=500)
    industry: str = Field(default="General", max_length=100)
    audience: str = Field(default="Cộng đồng sáng tạo", max_length=100)
    platform: str = Field(default="tiktok", max_length=40)


class RewriteContentInput(BaseModel):
    content: str = Field(min_length=2, max_length=4000)
    mode: str = Field(
        default="rewrite",
        pattern="^(rewrite|shorten|expand|tone|translate|grammar|optimize_title|variants)$",
    )
    target_tone: str = Field(default="Chuyên nghiệp", max_length=80)
    target_language: str = Field(default="en", max_length=30)


class ContentCalendarInput(BaseModel):
    topic: str = Field(min_length=2, max_length=500)
    platform: str = Field(default="tiktok", max_length=40)
    days: int = Field(default=7)
    save_to_db: bool = False


class VideoPlannerInput(BaseModel):
    concept: str = Field(min_length=2, max_length=1000)
    duration_sec: int = Field(default=30, ge=10, le=180)


class MultimodalMediaInput(BaseModel):
    media_id: str
    question: str = Field(default="Hãy phân tích nội dung tệp media này.", max_length=1000)


TOOL_REGISTRY: dict[str, ToolDefinition] = {
    "generate_content_ideas": ToolDefinition(
        name="generate_content_ideas",
        description="Tạo danh sách ý tưởng video kèm hook, góc tiếp cận, thời lượng và CTA.",
    ),
    "generate_video_script": ToolDefinition(
        name="generate_video_script",
        description="Viết kịch bản video chi tiết theo phân cảnh, voice-over và chữ trên màn hình.",
    ),
    "generate_caption": ToolDefinition(
        name="generate_caption",
        description="Tạo caption theo thể loại và sắc thái giọng điệu.",
    ),
    "generate_hashtags": ToolDefinition(
        name="generate_hashtags",
        description="Phân nhóm hashtag Broad, Niche, Topic và Brand theo nền tảng.",
    ),
    "rewrite_content": ToolDefinition(
        name="rewrite_content",
        description="Viết lại, rút gọn, mở rộng, sửa ngữ pháp, dịch hoặc tối ưu tiêu đề.",
    ),
    "summarize_content": ToolDefinition(
        name="summarize_content",
        description="Tóm tắt văn bản dài hoặc hội thoại có trích xuất ý chính.",
    ),
    "analyze_image": ToolDefinition(
        name="analyze_image",
        description="Phân tích hình ảnh đã upload bằng model hỗ trợ Vision.",
    ),
    "analyze_video": ToolDefinition(
        name="analyze_video",
        description="Phân tích video khi model đa phương thức được cấu hình.",
    ),
    "generate_content_calendar": ToolDefinition(
        name="generate_content_calendar",
        description="Lập lịch nội dung 7, 14 hoặc 30 ngày cho creator.",
    ),
    "suggest_video_scenes": ToolDefinition(
        name="suggest_video_scenes",
        description="Đề xuất kịch bản phân cảnh chuẩn bị đưa sang Video Editor.",
    ),
}


@dataclass(frozen=True, slots=True)
class ToolValidationContext:
    tool: ToolDefinition
    validated_args: dict[str, Any]


def validate_tool_invocation(
    *,
    tool_name: str,
    raw_args: dict[str, Any],
    user_role: str,
    allowlist: tuple[str, ...] | None = None,
) -> ToolValidationContext:
    spec = TOOL_REGISTRY.get(tool_name)
    if spec is None:
        raise ValidationAppError(
            code="TOOL_NOT_ALLOWED",
            message=f"Tool '{tool_name}' không tồn tại trong allowlist hệ thống.",
        )
    if allowlist is not None and tool_name not in allowlist:
        raise ForbiddenError(
            code="TOOL_OUT_OF_SCOPE",
            message=f"Tool '{tool_name}' không được phép gọi trong ngữ cảnh hiện tại.",
        )
    if spec.required_roles and user_role not in spec.required_roles:
        raise ForbiddenError(
            code="TOOL_ROLE_FORBIDDEN",
            message=f"Vai trò '{user_role}' không có quyền dùng tool '{tool_name}'.",
        )
    return ToolValidationContext(tool=spec, validated_args=raw_args)
