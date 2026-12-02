from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from modules.ai_agents.models import AIAgent, AIToolConfig, AIWorkflow


@dataclass(frozen=True, slots=True)
class AgentCatalogEntry:
    name: str
    display_name: str
    description: str
    capabilities: tuple[str, ...]
    allowed_tools: tuple[str, ...]
    permission_scope: str = "USER"
    timeout_seconds: int = 60


@dataclass(frozen=True, slots=True)
class ToolCatalogEntry:
    name: str
    category: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    permission_scope: str = "ai:use"
    risk_level: str = "LOW"
    requires_approval: bool = False
    idempotent: bool = True
    timeout_seconds: int = 30
    max_retries: int = 1


@dataclass(frozen=True, slots=True)
class WorkflowCatalogEntry:
    slug: str
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    approval_checkpoints: tuple[str, ...]
    steps: tuple[dict[str, Any], ...]


AGENT_CATALOG: dict[str, AgentCatalogEntry] = {
    "general_assistant": AgentCatalogEntry(
        name="general_assistant",
        display_name="General Assistant Agent",
        description=(
            "Hiểu mục tiêu tổng quát, phân tích yêu cầu, tổng hợp kết quả và giải thích rõ ràng."
        ),
        capabilities=("goal_analysis", "orchestration", "synthesis", "formatting"),
        allowed_tools=(
            "summarize_content",
            "format_content",
            "validate_output",
            "calculate_duration",
            "search_knowledge",
        ),
    ),
    "research_agent": AgentCatalogEntry(
        name="research_agent",
        display_name="Research Agent",
        description=(
            "Nghiên cứu chủ đề từ kho tri thức được cấp quyền & xu hướng nội bộ, "
            "phân biệt rõ nguồn xác minh và suy luận."
        ),
        capabilities=("topic_research", "trend_discovery", "fact_verification", "briefing"),
        allowed_tools=(
            "search_knowledge",
            "retrieve_document",
            "summarize_document",
            "summarize_content",
            "get_own_posts",
        ),
    ),
    "creator_agent": AgentCatalogEntry(
        name="creator_agent",
        display_name="Creator Agent",
        description=(
            "Tạo ý tưởng, viết kịch bản, viết caption, gợi ý hashtag "
            "và tối ưu nội dung qua Creator Assistant."
        ),
        capabilities=("ideation", "script_writing", "captioning", "hashtags", "rewriting"),
        allowed_tools=(
            "generate_ideas",
            "generate_script",
            "generate_caption",
            "generate_hashtags",
            "rewrite_content",
        ),
    ),
    "video_production_agent": AgentCatalogEntry(
        name="video_production_agent",
        display_name="Video Production Agent",
        description=(
            "Chia phân cảnh, đề xuất góc máy/nhịp chuyển cảnh, dựng timeline blueprint "
            "và tạo bản nháp Video Editor khi được duyệt."
        ),
        capabilities=("scene_planning", "shot_list", "timeline_blueprint", "project_drafting"),
        allowed_tools=(
            "generate_scene_plan",
            "generate_timeline_blueprint",
            "validate_video_project",
            "list_user_media",
            "get_media_metadata",
            "get_media_status",
            "calculate_duration",
            "create_video_project_draft",
        ),
    ),
    "content_analyst_agent": AgentCatalogEntry(
        name="content_analyst_agent",
        display_name="Content Analyst Agent",
        description=(
            "Đánh giá hook 3 giây đầu, cấu trúc kể chuyện và đề xuất cải thiện thực tế "
            "(không cam kết viral)."
        ),
        capabilities=("hook_review", "script_evaluation", "storytelling_critique"),
        allowed_tools=("analyze_content", "validate_output", "calculate_duration"),
    ),
    "social_assistant_agent": AgentCatalogEntry(
        name="social_assistant_agent",
        display_name="Social Assistant Agent",
        description=(
            "Kiểm tra hồ sơ/bài viết của chính user, tạo bản nháp bài viết "
            "và chuẩn bị xuất bản có phê duyệt."
        ),
        capabilities=("profile_summary", "post_drafting", "publication_preparation"),
        allowed_tools=(
            "get_own_profile",
            "get_own_posts",
            "create_post_draft",
            "prepare_post_publication",
        ),
    ),
    "knowledge_agent": AgentCatalogEntry(
        name="knowledge_agent",
        display_name="Knowledge Agent",
        description=(
            "Tìm kiếm và tổng hợp tài liệu RAG được phân lập quyền của VYRO và cá nhân user."
        ),
        capabilities=("rag_search", "document_retrieval", "document_summarization"),
        allowed_tools=("search_knowledge", "retrieve_document", "summarize_document"),
    ),
}


TOOL_CATALOG: dict[str, ToolCatalogEntry] = {
    # AI Tools (reusing Prompt 09 Creator & LLM Services)
    "generate_ideas": ToolCatalogEntry(
        name="generate_ideas",
        category="AI",
        description="Sinh danh sách ý tưởng nội dung cho nền tảng mục tiêu.",
        input_schema={"topic": "str", "platform": "str", "count": "int"},
        output_schema={"ideas": "list[dict]"},
    ),
    "generate_script": ToolCatalogEntry(
        name="generate_script",
        category="AI",
        description="Viết kịch bản video chi tiết theo phân cảnh, lời thoại và chữ màn hình.",
        input_schema={"topic": "str", "duration_sec": "int", "audience": "str", "style": "str"},
        output_schema={"hook": "str", "scenes": "list", "voice_over": "str", "cta": "str"},
    ),
    "generate_caption": ToolCatalogEntry(
        name="generate_caption",
        category="AI",
        description="Tạo các phương án caption theo ngữ cảnh và giọng điệu.",
        input_schema={"topic": "str", "caption_type": "str", "tone": "str"},
        output_schema={"variants": "dict"},
    ),
    "generate_hashtags": ToolCatalogEntry(
        name="generate_hashtags",
        category="AI",
        description="Phân nhóm hashtag Broad/Niche/Topic/Brand.",
        input_schema={"topic": "str", "platform": "str", "audience": "str"},
        output_schema={"groups": "dict"},
    ),
    "rewrite_content": ToolCatalogEntry(
        name="rewrite_content",
        category="AI",
        description="Viết lại, rút gọn, sửa ngữ pháp hoặc tạo phương án hook thay thế.",
        input_schema={"content": "str", "mode": "str", "target_tone": "str"},
        output_schema={"primary_output": "str", "variants": "list"},
    ),
    "summarize_content": ToolCatalogEntry(
        name="summarize_content",
        category="AI",
        description="Tổng hợp nội dung và trích xuất ý chính theo ngữ cảnh nhiệm vụ.",
        input_schema={"content": "str", "max_points": "int"},
        output_schema={"summary": "str", "key_points": "list[str]"},
    ),
    "analyze_content": ToolCatalogEntry(
        name="analyze_content",
        category="AI",
        description="Đánh giá hook, nhịp kể chuyện và chấm điểm chất lượng kịch bản/caption.",
        input_schema={"content": "str", "target_duration_sec": "int"},
        output_schema={
            "score": "int",
            "strengths": "list",
            "weak_points": "list",
            "suggestions": "list",
        },
    ),
    # Media Tools
    "list_user_media": ToolCatalogEntry(
        name="list_user_media",
        category="MEDIA",
        description="Liệt kê các tệp media thuộc quyền sở hữu của chính user hiện tại.",
        input_schema={"media_type": "str | None", "limit": "int"},
        output_schema={"items": "list[dict]"},
    ),
    "get_media_metadata": ToolCatalogEntry(
        name="get_media_metadata",
        category="MEDIA",
        description="Đọc metadata thực tế của MediaAsset thuộc quyền user.",
        input_schema={"media_id": "uuid"},
        output_schema={"media_id": "str", "media_kind": "str", "status": "str"},
    ),
    "get_media_status": ToolCatalogEntry(
        name="get_media_status",
        category="MEDIA",
        description="Kiểm tra tiến trình xử lý media (QUEUED/PROCESSING/READY).",
        input_schema={"media_id": "uuid"},
        output_schema={"status": "str", "progress_pct": "int"},
    ),
    "create_video_project_draft": ToolCatalogEntry(
        name="create_video_project_draft",
        category="MEDIA",
        description=(
            "Tạo dự án nháp thực tế trong VYRO Video Editor Studio (cần phê duyệt người dùng)."
        ),
        input_schema={"title": "str", "aspect_ratio": "str", "overlays": "list"},
        output_schema={"project_id": "str", "editor_url": "str"},
        permission_scope="post:create",
        risk_level="MEDIUM",
        requires_approval=True,
        idempotent=True,
    ),
    # Video Tools
    "generate_scene_plan": ToolCatalogEntry(
        name="generate_scene_plan",
        category="VIDEO",
        description="Lập danh sách phân cảnh, shot list, góc quay và chuyển cảnh.",
        input_schema={"concept": "str", "duration_sec": "int"},
        output_schema={"scenes": "list", "editor_ready_overlays": "list"},
    ),
    "generate_timeline_blueprint": ToolCatalogEntry(
        name="generate_timeline_blueprint",
        category="VIDEO",
        description=(
            "Chuyển đổi danh sách phân cảnh thành ProjectGraphPayload hợp lệ cho Video Editor."
        ),
        input_schema={"title": "str", "duration_sec": "int", "scenes": "list"},
        output_schema={"timeline_json": "dict", "duration_ms": "int", "validated": "bool"},
    ),
    "validate_video_project": ToolCatalogEntry(
        name="validate_video_project",
        category="VIDEO",
        description=(
            "Kiểm tra giới hạn 180s và tài sản media tham chiếu trước khi lưu Video Project."
        ),
        input_schema={"project_id": "uuid | None", "timeline_json": "dict"},
        output_schema={"valid": "bool", "issues": "list"},
    ),
    # Social Tools
    "get_own_profile": ToolCatalogEntry(
        name="get_own_profile",
        category="SOCIAL",
        description="Đọc thông tin hồ sơ của chính người dùng đang đăng nhập.",
        input_schema={},
        output_schema={"username": "str", "display_name": "str", "posts_count": "int"},
    ),
    "get_own_posts": ToolCatalogEntry(
        name="get_own_posts",
        category="SOCIAL",
        description="Đọc danh sách bài viết của chính người dùng và thống kê tương tác.",
        input_schema={"limit": "int"},
        output_schema={"posts": "list", "analytics": "dict"},
    ),
    "create_post_draft": ToolCatalogEntry(
        name="create_post_draft",
        category="SOCIAL",
        description="Lưu bản nháp bài viết (status=DRAFT) vào Social Feed của user (idempotent).",
        input_schema={"caption": "str", "hashtags": "list[str]", "post_type": "str"},
        output_schema={"post_id": "str", "status": "str"},
        permission_scope="post:create",
        risk_level="LOW",
        requires_approval=False,
        idempotent=True,
    ),
    "prepare_post_publication": ToolCatalogEntry(
        name="prepare_post_publication",
        category="SOCIAL",
        description="Xuất bản bài viết công khai lên Social Feed (bắt buộc qua Human Approval).",
        input_schema={"caption": "str", "hashtags": "list[str]", "visibility": "str"},
        output_schema={"post_id": "str", "status": "str"},
        permission_scope="post:create",
        risk_level="HIGH",
        requires_approval=True,
        idempotent=True,
    ),
    # Knowledge Tools
    "search_knowledge": ToolCatalogEntry(
        name="search_knowledge",
        category="KNOWLEDGE",
        description="Tìm kiếm tri thức RAG trong phạm vi tài liệu được phép của user.",
        input_schema={"query": "str", "top_k": "int"},
        output_schema={"sources": "list[dict]", "verified_count": "int"},
    ),
    "retrieve_document": ToolCatalogEntry(
        name="retrieve_document",
        category="KNOWLEDGE",
        description="Đọc chi tiết nội dung tài liệu RAG được phép truy cập.",
        input_schema={"doc_id": "uuid"},
        output_schema={"title": "str", "content": "str", "visibility": "str"},
    ),
    "summarize_document": ToolCatalogEntry(
        name="summarize_document",
        category="KNOWLEDGE",
        description="Tóm tắt nội dung tài liệu tri thức thành các gạch đầu dòng xác thực.",
        input_schema={"doc_id": "uuid"},
        output_schema={"title": "str", "summary": "str"},
    ),
    # Utility Tools
    "calculate_duration": ToolCatalogEntry(
        name="calculate_duration",
        category="UTILITY",
        description=(
            "Tính tổng thời lượng phân cảnh (giây & millisecond) và kiểm tra giới hạn 180s."
        ),
        input_schema={"scenes": "list"},
        output_schema={"total_sec": "int", "total_ms": "int", "within_limit": "bool"},
    ),
    "format_content": ToolCatalogEntry(
        name="format_content",
        category="UTILITY",
        description="Định dạng đầu ra kết hợp kịch bản, caption và hashtag gọn gàng.",
        input_schema={"title": "str", "sections": "dict"},
        output_schema={"formatted_markdown": "str"},
    ),
    "validate_output": ToolCatalogEntry(
        name="validate_output",
        category="UTILITY",
        description="Kiểm tra tính đầy đủ, độ dài và cấu trúc đầu ra của bước trước.",
        input_schema={"payload": "dict", "required_keys": "list[str]"},
        output_schema={"valid": "bool", "missing_keys": "list[str]"},
    ),
}


WORKFLOW_CATALOG: dict[str, WorkflowCatalogEntry] = {
    "ai_content_creation": WorkflowCatalogEntry(
        slug="ai_content_creation",
        name="AI Content Creation Workflow",
        description=(
            "Nghiên cứu chủ đề -> Ý tưởng -> Kịch bản -> [Song song: Caption & Hashtags] "
            "-> Đánh giá & Lưu bản nháp."
        ),
        input_schema={
            "topic": "Chủ đề nội dung",
            "platform": "tiktok | instagram_reels | youtube_shorts",
            "audience": "Đối tượng khán giả",
            "tone": "Giọng điệu",
            "duration_sec": 60,
        },
        output_schema={"ideas": "list", "script": "dict", "caption": "dict", "hashtags": "dict"},
        approval_checkpoints=(),
        steps=(
            {
                "key": "research_topic",
                "title": "Nghiên cứu chủ đề & Kho tri thức RAG",
                "agent": "research_agent",
                "tool": "search_knowledge",
                "group": 0,
                "depends_on": [],
            },
            {
                "key": "brainstorm_ideas",
                "title": "Lên danh sách ý tưởng nội dung",
                "agent": "creator_agent",
                "tool": "generate_ideas",
                "group": 1,
                "depends_on": ["research_topic"],
            },
            {
                "key": "write_script",
                "title": "Viết kịch bản & Hook mở đầu",
                "agent": "creator_agent",
                "tool": "generate_script",
                "group": 2,
                "depends_on": ["brainstorm_ideas"],
            },
            {
                "key": "write_caption",
                "title": "Tạo biến thể Caption (Song song)",
                "agent": "creator_agent",
                "tool": "generate_caption",
                "group": 3,
                "depends_on": ["write_script"],
            },
            {
                "key": "build_hashtags",
                "title": "Phân nhóm Hashtag mục tiêu (Song song)",
                "agent": "creator_agent",
                "tool": "generate_hashtags",
                "group": 3,
                "depends_on": ["write_script"],
            },
            {
                "key": "analyze_quality",
                "title": "Đánh giá chất lượng & kiểm tra định dạng",
                "agent": "content_analyst_agent",
                "tool": "analyze_content",
                "group": 4,
                "depends_on": ["write_script", "write_caption", "build_hashtags"],
            },
        ),
    ),
    "ai_video_production_planning": WorkflowCatalogEntry(
        slug="ai_video_production_planning",
        name="TikTok Video Production Workflow",
        description=(
            "Nghiên cứu -> Ý tưởng -> Kịch bản -> Phân cảnh -> Phân tích -> Tối ưu có điều kiện "
            "-> Caption/Hashtag/Timeline song song -> Phê duyệt tạo Video Project."
        ),
        input_schema={
            "topic": "Chủ đề video (vd: Chăm sóc heo trước Tết)",
            "platform": "tiktok",
            "audience": "Người quan tâm chủ đề",
            "style": "Gần gũi, thực tế",
            "duration_sec": 60,
        },
        output_schema={
            "script": "dict",
            "scene_plan": "dict",
            "timeline_blueprint": "dict",
            "project_draft": "dict | None",
        },
        approval_checkpoints=("create_project_draft",),
        steps=(
            {
                "key": "research_context",
                "title": "Tra cứu nguồn RAG & xu hướng VYRO",
                "agent": "research_agent",
                "tool": "search_knowledge",
                "group": 0,
                "depends_on": [],
            },
            {
                "key": "generate_video_ideas",
                "title": "Xác định góc tiếp cận & Ý tưởng video",
                "agent": "creator_agent",
                "tool": "generate_ideas",
                "group": 1,
                "depends_on": ["research_context"],
            },
            {
                "key": "draft_video_script",
                "title": "Viết kịch bản lời thoại theo thời lượng",
                "agent": "creator_agent",
                "tool": "generate_script",
                "group": 2,
                "depends_on": ["generate_video_ideas"],
            },
            {
                "key": "plan_scenes_shots",
                "title": "Chia phân cảnh, góc máy & chuyển cảnh",
                "agent": "video_production_agent",
                "tool": "generate_scene_plan",
                "group": 3,
                "depends_on": ["draft_video_script"],
            },
            {
                "key": "review_script_hook",
                "title": "Content Analyst đánh giá cấu trúc kịch bản",
                "agent": "content_analyst_agent",
                "tool": "analyze_content",
                "group": 4,
                "depends_on": ["draft_video_script", "plan_scenes_shots"],
            },
            {
                "key": "refine_if_needed",
                "title": "Chỉnh sửa lời thoại nếu điểm cấu trúc < 85",
                "agent": "creator_agent",
                "tool": "rewrite_content",
                "group": 5,
                "depends_on": ["review_script_hook"],
                "condition_expr": "needs_refinement",
            },
            {
                "key": "parallel_caption",
                "title": "Tạo Caption cho video (Song song)",
                "agent": "creator_agent",
                "tool": "generate_caption",
                "group": 6,
                "depends_on": ["review_script_hook"],
            },
            {
                "key": "parallel_hashtags",
                "title": "Đề xuất Hashtag phù hợp (Song song)",
                "agent": "creator_agent",
                "tool": "generate_hashtags",
                "group": 6,
                "depends_on": ["review_script_hook"],
            },
            {
                "key": "build_timeline",
                "title": "Xây dựng Timeline Blueprint cho Video Editor (Song song)",
                "agent": "video_production_agent",
                "tool": "generate_timeline_blueprint",
                "group": 6,
                "depends_on": ["plan_scenes_shots"],
            },
            {
                "key": "create_project_draft",
                "title": "Xác nhận tạo bản nháp dự án trong VYRO Video Editor",
                "agent": "video_production_agent",
                "tool": "create_video_project_draft",
                "group": 7,
                "depends_on": ["build_timeline", "parallel_caption", "parallel_hashtags"],
                "requires_approval": True,
            },
        ),
    ),
    "ai_content_improvement": WorkflowCatalogEntry(
        slug="ai_content_improvement",
        name="AI Content Improvement Workflow",
        description=(
            "Phân tích điểm yếu -> [Song song: Viết lại bản hoàn chỉnh & Tạo hook thay thế] "
            "-> Kiểm tra chất lượng đầu ra."
        ),
        input_schema={"content": "Kịch bản hoặc caption hiện có", "target_tone": "Chuyên nghiệp"},
        output_schema={
            "analysis": "dict",
            "revised_version": "dict",
            "alternative_hooks": "dict",
        },
        approval_checkpoints=(),
        steps=(
            {
                "key": "diagnose_content",
                "title": "Phân tích điểm mạnh, điểm yếu & độ rõ hook",
                "agent": "content_analyst_agent",
                "tool": "analyze_content",
                "group": 0,
                "depends_on": [],
            },
            {
                "key": "rewrite_improved",
                "title": "Viết lại phiên bản tối ưu hoàn chỉnh (Song song)",
                "agent": "creator_agent",
                "tool": "rewrite_content",
                "group": 1,
                "depends_on": ["diagnose_content"],
            },
            {
                "key": "generate_alt_hooks",
                "title": "Đề xuất bộ Hook thay thế thu hút hơn (Song song)",
                "agent": "creator_agent",
                "tool": "rewrite_content",
                "group": 1,
                "depends_on": ["diagnose_content"],
            },
            {
                "key": "verify_improved_output",
                "title": "Kiểm định cấu trúc & hoàn thiện bản đề xuất",
                "agent": "general_assistant",
                "tool": "format_content",
                "group": 2,
                "depends_on": ["rewrite_improved", "generate_alt_hooks"],
            },
        ),
    ),
}


async def ensure_agent_platform_seeded(session: AsyncSession) -> None:
    """Đồng bộ bảng ai_agents, ai_tools, ai_workflows idempotent (giữ cấu hình Admin)."""
    existing_agents = {a.name: a for a in (await session.execute(select(AIAgent))).scalars().all()}
    changed = False
    for entry in AGENT_CATALOG.values():
        if entry.name not in existing_agents:
            session.add(
                AIAgent(
                    id=generate_uuid7(),
                    name=entry.name,
                    display_name=entry.display_name,
                    description=entry.description,
                    version="1.0.0",
                    capabilities_json=list(entry.capabilities),
                    allowed_tools_json=list(entry.allowed_tools),
                    configuration_json={},
                    permission_scope=entry.permission_scope,
                    timeout_seconds=entry.timeout_seconds,
                    status="ACTIVE",
                )
            )
            changed = True

    existing_tools = {
        t.name: t for t in (await session.execute(select(AIToolConfig))).scalars().all()
    }
    for t_entry in TOOL_CATALOG.values():
        if t_entry.name not in existing_tools:
            session.add(
                AIToolConfig(
                    id=generate_uuid7(),
                    name=t_entry.name,
                    category=t_entry.category,
                    description=t_entry.description,
                    input_schema_json=t_entry.input_schema,
                    output_schema_json=t_entry.output_schema,
                    permission_scope=t_entry.permission_scope,
                    risk_level=t_entry.risk_level,
                    requires_approval=t_entry.requires_approval,
                    idempotent=t_entry.idempotent,
                    timeout_seconds=t_entry.timeout_seconds,
                    max_retries=t_entry.max_retries,
                    enabled=True,
                )
            )
            changed = True

    existing_wfs = {w.slug: w for w in (await session.execute(select(AIWorkflow))).scalars().all()}
    for wf in WORKFLOW_CATALOG.values():
        if wf.slug not in existing_wfs:
            session.add(
                AIWorkflow(
                    id=generate_uuid7(),
                    slug=wf.slug,
                    name=wf.name,
                    description=wf.description,
                    definition_json={
                        "input_schema": wf.input_schema,
                        "output_schema": wf.output_schema,
                        "approval_checkpoints": list(wf.approval_checkpoints),
                        "steps": list(wf.steps),
                    },
                    version="1.0.0",
                    status="ACTIVE",
                )
            )
            changed = True

    if changed:
        await session.commit()
