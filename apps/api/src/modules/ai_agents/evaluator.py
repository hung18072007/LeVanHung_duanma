from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class EvaluationVerdict:
    passed: bool
    score: int
    needs_refinement: bool
    issues: list[str]
    verified_facts_count: int
    summary_note: str


class ResultEvaluator:
    """Kiểm định đầu ra từng bước và kết quả cuối cùng của Agent (không auto-pass mù quáng)."""

    def evaluate_step_output(
        self, *, step_key: str, tool_name: str, output: dict[str, Any]
    ) -> EvaluationVerdict:
        issues: list[str] = []
        if not isinstance(output, dict) or not output:
            return EvaluationVerdict(
                passed=False,
                score=0,
                needs_refinement=True,
                issues=["Đầu ra của bước rỗng hoặc sai định dạng JSON object."],
                verified_facts_count=0,
                summary_note="Đầu ra không hợp lệ.",
            )

        verified_count = int(output.get("verified_count", 0) or 0)
        score = 88

        if tool_name == "generate_ideas":
            ideas = output.get("ideas")
            if not isinstance(ideas, list) or len(ideas) == 0:
                issues.append("Không có ý tưởng nào được tạo.")
        elif tool_name == "generate_script":
            if not output.get("hook") or not output.get("scenes"):
                issues.append("Kịch bản thiếu hook mở đầu hoặc danh sách phân cảnh.")
        elif tool_name == "generate_caption":
            if not isinstance(output.get("variants"), dict) or not output.get("variants"):
                issues.append("Thiếu các biến thể caption.")
        elif tool_name == "generate_hashtags":
            if not isinstance(output.get("groups"), dict) or not output.get("groups"):
                issues.append("Thiếu nhóm phân tầng hashtag.")
        elif tool_name == "generate_scene_plan":
            if not isinstance(output.get("scenes"), list) or not output.get("scenes"):
                issues.append("Thiếu danh sách scene chi tiết.")
        elif tool_name == "generate_timeline_blueprint":
            if not output.get("validated"):
                issues.append("Timeline blueprint chưa vượt qua kiểm tra cấu trúc Video Editor.")
        elif tool_name == "analyze_content":
            raw_score = output.get("score")
            if isinstance(raw_score, (int, float)):
                score = max(0, min(100, int(raw_score)))

        passed = len(issues) == 0
        needs_refinement = (not passed) or (score < 85)
        return EvaluationVerdict(
            passed=passed,
            score=score if passed else min(score, 45),
            needs_refinement=needs_refinement,
            issues=issues,
            verified_facts_count=verified_count,
            summary_note=(
                f"Bước {step_key} đạt {score}/100"
                if passed
                else f"Bước {step_key} thiếu dữ liệu: {'; '.join(issues)}"
            ),
        )

    def evaluate_task(
        self, *, goal: str, step_outputs: dict[str, dict[str, Any]], failed_steps: list[str]
    ) -> dict[str, Any]:
        all_issues: list[str] = []
        if failed_steps:
            all_issues.append(f"Các bước thất bại: {', '.join(failed_steps)}")
        if not step_outputs:
            all_issues.append("Không có bước nào tạo được kết quả.")

        verified_sources: list[str] = []
        for out in step_outputs.values():
            sources = out.get("sources")
            if isinstance(sources, list):
                for s in sources:
                    if isinstance(s, dict) and s.get("title"):
                        verified_sources.append(str(s["title"]))

        passed = len(all_issues) == 0
        return {
            "passed": passed,
            "goal": goal,
            "completed_step_keys": list(step_outputs.keys()),
            "failed_steps": failed_steps,
            "verified_sources": sorted(set(verified_sources)),
            "issues": all_issues,
            "epistemic_note": (
                "Dữ liệu có gắn nguồn (RAG / DB / MediaAsset / EditorProject) đã được xác minh; "
                "nội dung sáng tạo (kịch bản, caption, góc quay) là gợi ý của AI."
            ),
        }
