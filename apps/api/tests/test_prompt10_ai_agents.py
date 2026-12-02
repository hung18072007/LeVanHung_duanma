import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.email_sender import email_sender
from core_shared.exceptions import ForbiddenError, ValidationAppError
from modules.ai_agents.models import AIApproval, AITask, AITaskStep, AIToolExecution
from modules.ai_agents.planner import PlannedStep, TaskPlanner
from modules.ai_agents.security import block_dangerous_tool_payload
from modules.users_auth.models import User


async def _register_user(client: AsyncClient, prefix: str) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    email = f"{prefix}_{suffix}@example.com"
    username = f"{prefix}_{suffix}"
    email_sender.sent_outbox.clear()
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": f"Agent User {prefix}",
            "password": "StrongPassword123!",
        },
    )
    assert res.status_code == 201, res.text
    uid = str(res.json()["data"]["user_id"])
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None
    ver = await client.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
    assert ver.status_code == 200, ver.text
    return {
        "user_id": uid,
        "token": str(ver.json()["data"]["access_token"]),
        "username": username,
    }


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_agent_registry_tools_and_workflows_discovery(client: AsyncClient) -> None:
    user = await _register_user(client, "reg_disc")
    h = _auth(user["token"])

    ag_res = await client.get("/api/v1/ai/agents?autonomous=true", headers=h)
    assert ag_res.status_code == 200, ag_res.text
    names = {a["name"] for a in ag_res.json()["data"]}
    assert {
        "general_assistant",
        "research_agent",
        "creator_agent",
        "video_production_agent",
        "content_analyst_agent",
        "social_assistant_agent",
        "knowledge_agent",
    }.issubset(names)

    one_ag = await client.get("/api/v1/ai/agents/video_production_agent", headers=h)
    assert one_ag.status_code == 200
    assert one_ag.json()["data"]["name"] == "video_production_agent"

    tools_res = await client.get("/api/v1/ai/agent-tools", headers=h)
    assert tools_res.status_code == 200
    t_names = {t["name"] for t in tools_res.json()["data"]}
    assert {
        "generate_ideas",
        "generate_script",
        "create_video_project_draft",
        "create_post_draft",
        "prepare_post_publication",
        "search_knowledge",
        "calculate_duration",
    }.issubset(t_names)

    wf_res = await client.get("/api/v1/ai/workflows", headers=h)
    assert wf_res.status_code == 200
    wf_slugs = {w["slug"] for w in wf_res.json()["data"]}
    assert {
        "ai_content_creation",
        "ai_video_production_planning",
        "ai_content_improvement",
    }.issubset(wf_slugs)


@pytest.mark.asyncio
async def test_planner_bounds_and_dangerous_tool_guardrails() -> None:
    planner = TaskPlanner()

    # Rejects too many steps
    too_many = [
        PlannedStep(
            step_order=i + 1,
            step_key=f"s_{i}",
            title="step",
            agent_name="general_assistant",
            tool_name="summarize_content",
            execution_group=i,
            depends_on=[],
            condition_expr=None,
            requires_approval=False,
            input_json={},
        )
        for i in range(15)
    ]
    with pytest.raises(ValidationAppError):
        planner.validate_plan(steps=too_many, max_steps=12)

    # Rejects tool outside agent allowed_tools
    with pytest.raises(ValidationAppError):
        planner.validate_plan(
            steps=[
                PlannedStep(
                    step_order=1,
                    step_key="bad",
                    title="bad",
                    agent_name="content_analyst_agent",
                    tool_name="prepare_post_publication",
                    execution_group=0,
                    depends_on=[],
                    condition_expr=None,
                    requires_approval=True,
                    input_json={},
                )
            ],
            max_steps=12,
        )

    # Rejects SQL injection, shell commands, path traversal & SSRF
    for bad_payload in (
        {"query": "test; DROP TABLE users; --"},
        {"content": "__import__('os').system('rm -rf /')"},
        {"title": "../../etc/passwd"},
        {"caption": "check http://169.254.169.254/latest/meta-data/"},
        {"caption": "probe http://127.0.0.1:8000/internal"},
    ):
        with pytest.raises(ForbiddenError):
            block_dangerous_tool_payload(bad_payload)


@pytest.mark.asyncio
async def test_workflows_a_and_c_execution_and_sse_events(client: AsyncClient) -> None:
    user = await _register_user(client, "wf_ac")
    h = _auth(user["token"])

    # Workflow A: Content Creation
    wf_a = await client.post(
        "/api/v1/workflows/ai_content_creation/execute",
        headers=h,
        json={"inputs": {"topic": "Mẹo quay vlog buổi sáng", "duration_sec": 45}},
    )
    # Verify exact prefix /ai/workflows/...
    assert wf_a.status_code == 404

    wf_a = await client.post(
        "/api/v1/ai/workflows/ai_content_creation/execute",
        headers=h,
        json={"inputs": {"topic": "Mẹo quay vlog buổi sáng", "duration_sec": 45}},
    )
    assert wf_a.status_code == 201, wf_a.text
    task_a = wf_a.json()["data"]
    assert task_a["status"] == "COMPLETED"
    assert task_a["progress_pct"] == 100
    assert task_a["evaluation"]["passed"] is True
    assert "write_script" in task_a["result"]["outputs"]

    # Workflow C: Content Improvement + SSE stream replay
    wf_c = await client.post(
        "/api/v1/ai/workflows/ai_content_improvement/execute",
        headers=h,
        json={"inputs": {"content": "Video hôm nay giới thiệu góc quay tối giản."}},
    )
    assert wf_c.status_code == 201, wf_c.text
    task_c = wf_c.json()["data"]
    assert task_c["status"] == "COMPLETED"
    assert len(task_c["steps"]) == 4

    ev_res = await client.get(f"/api/v1/ai/agent-tasks/{task_c['id']}/events", headers=h)
    assert ev_res.status_code == 200
    assert "text/event-stream" in ev_res.headers["content-type"]
    assert "event: task_completed" in ev_res.text


@pytest.mark.asyncio
async def test_video_workflow_approval_reuse_expiration_and_idor(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    alice = await _register_user(client, "alice_agent")
    bob = await _register_user(client, "bob_agent")
    ha = _auth(alice["token"])
    hb = _auth(bob["token"])

    # Natural language TikTok 60s video goal -> pauses at WAITING_APPROVAL before Editor Project
    task_res = await client.post(
        "/api/v1/ai/agent-tasks",
        headers=ha,
        json={
            "goal": "Hãy giúp tôi chuẩn bị một video TikTok 60 giây về chăm sóc heo trước Tết.",
        },
    )
    assert task_res.status_code == 201, task_res.text
    task = task_res.json()["data"]
    assert task["workflow_slug"] == "ai_video_production_planning"
    assert task["status"] == "WAITING_APPROVAL"
    assert len(task["approvals"]) == 1
    approval_id = task["approvals"][0]["id"]

    # Must NOT have created any Video Project yet before user approval
    proj_before = await client.get("/api/v1/video-projects", headers=ha)
    assert proj_before.status_code == 200
    assert len(proj_before.json()["data"]) == 0

    # Bob cannot inspect Alice's task or approve Alice's approval (IDOR check)
    bob_task = await client.get(f"/api/v1/ai/agent-tasks/{task['id']}", headers=hb)
    assert bob_task.status_code in (403, 404)
    bob_apr = await client.post(f"/api/v1/ai/approvals/{approval_id}/approve", headers=hb)
    assert bob_apr.status_code in (403, 404)

    # Alice approves -> tool creates REAL Video Editor Project and consumes approval
    apr_res = await client.post(
        f"/api/v1/ai/approvals/{approval_id}/approve",
        headers=ha,
        json={"reason": "Đồng ý tạo bản nháp dự án Video Editor"},
    )
    assert apr_res.status_code == 200, apr_res.text
    done_task = apr_res.json()["data"]
    assert done_task["status"] == "COMPLETED"
    proj_out = done_task["result"]["outputs"]["create_project_draft"]
    assert proj_out["editor_url"].startswith("/studio/video-editor?projectId=")

    proj_after = await client.get("/api/v1/video-projects", headers=ha)
    assert len(proj_after.json()["data"]) == 1

    # Replay / reuse of consumed approval MUST fail
    reuse = await client.post(f"/api/v1/ai/approvals/{approval_id}/approve", headers=ha)
    assert reuse.status_code == 422

    # Second task: test Reject & Expired approval
    t2_res = await client.post(
        "/api/v1/ai/agent-tasks",
        headers=ha,
        json={"goal": "Tạo video TikTok 30 giây giới thiệu bàn phím cơ"},
    )
    t2 = t2_res.json()["data"]
    apr2_id = t2["approvals"][0]["id"]
    rej_res = await client.post(
        f"/api/v1/ai/approvals/{apr2_id}/reject",
        headers=ha,
        json={"reason": "Chỉ giữ kịch bản, chưa cần tạo project"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["data"]["status"] == "COMPLETED"
    assert len((await client.get("/api/v1/video-projects", headers=ha)).json()["data"]) == 1

    # Expired approval test
    t3_res = await client.post(
        "/api/v1/ai/agent-tasks",
        headers=ha,
        json={"goal": "Tạo video Reels 45 giây mẹo chụp ảnh"},
    )
    apr3_id = uuid.UUID(t3_res.json()["data"]["approvals"][0]["id"])
    apr3_row = (
        await db_session.execute(select(AIApproval).where(AIApproval.id == apr3_id))
    ).scalar_one()
    apr3_row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    await db_session.commit()

    exp_res = await client.post(f"/api/v1/ai/approvals/{apr3_id}/approve", headers=ha)
    assert exp_res.status_code == 422


@pytest.mark.asyncio
async def test_cancellation_restart_resume_idempotency_and_budget_guard(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _register_user(client, "resilience")
    h = _auth(user["token"])

    # Create pausing task -> Cancel
    res = await client.post(
        "/api/v1/ai/agent-tasks",
        headers=h,
        json={"goal": "Lên video TikTok 60 giây review góc học tập"},
    )
    tid = res.json()["data"]["id"]
    can_res = await client.post(f"/api/v1/ai/agent-tasks/{tid}/cancel", headers=h)
    assert can_res.status_code == 200
    assert can_res.json()["data"]["status"] == "CANCELED"

    # Simulated crash recovery via /resume with idempotency
    res2 = await client.post(
        "/api/v1/ai/agent-tasks",
        headers=h,
        json={"goal": "Tóm tắt hoạt động và tạo nháp bài viết trên VYRO"},
    )
    tid2 = uuid.UUID(res2.json()["data"]["id"])
    t_row = (await db_session.execute(select(AITask).where(AITask.id == tid2))).scalar_one()
    steps = (
        (
            await db_session.execute(
                select(AITaskStep)
                .where(AITaskStep.task_id == tid2)
                .order_by(AITaskStep.step_order.asc())
            )
        )
        .scalars()
        .all()
    )
    exec_before = len(
        (await db_session.execute(select(AIToolExecution).where(AIToolExecution.task_id == tid2)))
        .scalars()
        .all()
    )
    # Mark task & last step back to RUNNING as if interrupted mid-flight
    t_row.status = "RUNNING"
    steps[-1].status = "RUNNING"
    await db_session.commit()

    resumed = await client.post(f"/api/v1/ai/agent-tasks/{tid2}/resume", headers=h)
    assert resumed.status_code == 200
    assert resumed.json()["data"]["status"] == "COMPLETED"
    exec_after = len(
        (await db_session.execute(select(AIToolExecution).where(AIToolExecution.task_id == tid2)))
        .scalars()
        .all()
    )
    # Idempotency prevented duplicate Post creation / duplicate AIToolExecution insert!
    assert exec_after == exec_before

    # Budget protection test
    t_row.status = "RUNNING"
    t_row.estimated_cost_usd = t_row.max_budget_usd + 1.0
    steps[-1].status = "PENDING"
    await db_session.commit()
    budget_res = await client.post(f"/api/v1/ai/agent-tasks/{tid2}/resume", headers=h)
    assert budget_res.status_code == 200
    assert budget_res.json()["data"]["status"] == "FAILED"


@pytest.mark.asyncio
async def test_admin_ai_agent_management_and_rbac(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    normal = await _register_user(client, "norm_agent")
    admin_user = await _register_user(client, "admin_agent")

    db_user = (
        await db_session.execute(select(User).where(User.id == uuid.UUID(admin_user["user_id"])))
    ).scalar_one()
    db_user.role = "ADMIN"
    await db_session.commit()

    hn = _auth(normal["token"])
    ha = _auth(admin_user["token"])

    assert (await client.get("/api/v1/admin/ai-agents", headers=hn)).status_code == 403
    assert (await client.get("/api/v1/admin/ai-agent-analytics", headers=hn)).status_code == 403

    # Seed & view admin analytics
    assert (await client.get("/api/v1/admin/ai-agents", headers=ha)).status_code == 200
    assert (await client.get("/api/v1/admin/ai-tools", headers=ha)).status_code == 200
    assert (await client.get("/api/v1/admin/ai-workflows", headers=ha)).status_code == 200

    # Admin disables creator_agent -> user workflow fails cleanly instead of executing disabled
    dis = await client.patch(
        "/api/v1/admin/ai-agents/creator_agent",
        headers=ha,
        json={"status": "DISABLED", "reason": "Bảo trì Creator Agent"},
    )
    assert dis.status_code == 200
    assert dis.json()["data"]["status"] == "DISABLED"

    blocked_task = await client.post(
        "/api/v1/ai/workflows/ai_content_creation/execute",
        headers=hn,
        json={"inputs": {"topic": "Test disabled agent"}},
    )
    assert blocked_task.status_code == 201
    assert blocked_task.json()["data"]["status"] == "FAILED"

    # Re-enable creator_agent and check analytics/executions
    ena = await client.patch(
        "/api/v1/admin/ai-agents/creator_agent",
        headers=ha,
        json={"status": "ACTIVE", "reason": "Hoàn tất bảo trì"},
    )
    assert ena.status_code == 200

    analytics = await client.get("/api/v1/admin/ai-agent-analytics", headers=ha)
    assert analytics.status_code == 200
    assert analytics.json()["data"]["total_tasks"] >= 1
    assert len(analytics.json()["data"]["audit_logs"]) >= 1
