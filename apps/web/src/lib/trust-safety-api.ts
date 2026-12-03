import { apiFetch, type UserSummary } from "@/lib/api-client";

export type ReportTargetType =
  | "USER"
  | "POST"
  | "IMAGE"
  | "VIDEO"
  | "COMMENT"
  | "MESSAGE"
  | "CONVERSATION"
  | "PROFILE"
  | "LIVESTREAM";

export type ReportCategory =
  | "SPAM"
  | "HARASSMENT"
  | "BULLYING"
  | "HATE_SPEECH"
  | "VIOLENCE"
  | "THREATS"
  | "SEXUAL_EXPLOITATION"
  | "CHILD_SAFETY"
  | "SCAM"
  | "FRAUD"
  | "IMPERSONATION"
  | "COPYRIGHT"
  | "MISINFORMATION"
  | "SELF_HARM"
  | "ILLEGAL_CONTENT"
  | "OTHER";

export const REPORT_CATEGORIES: { value: ReportCategory; label: string; hint: string }[] = [
  { value: "SPAM", label: "Spam / Quảng cáo lặp", hint: "Tin rác, spam link hoặc thao túng tương tác" },
  { value: "HARASSMENT", label: "Quấy rối", hint: "Công kích cá nhân hoặc làm phiền liên tục" },
  { value: "BULLYING", label: "Bắt nạt", hint: "Xúc phạm, cô lập hoặc đe dọa tinh thần" },
  { value: "HATE_SPEECH", label: "Ngôn từ thù ghét", hint: "Kỳ thị chủng tộc, tôn giáo, giới tính" },
  { value: "VIOLENCE", label: "Bạo lực", hint: "Hình ảnh hoặc kích động bạo lực" },
  { value: "THREATS", label: "Đe dọa an toàn", hint: "Đe dọa gây thương tích hoặc nguy hiểm" },
  { value: "SEXUAL_EXPLOITATION", label: "Bóc lột tình dục", hint: "Nội dung khiêu dâm hoặc lạm dụng" },
  { value: "CHILD_SAFETY", label: "An toàn trẻ em", hint: "Nguy hại hoặc xâm hại trẻ vị thành niên" },
  { value: "SCAM", label: "Lừa đảo", hint: "Chiếm đoạt tài khoản, tiền bạc hoặc phishing" },
  { value: "FRAUD", label: "Gian lận", hint: "Giả mạo giao dịch hoặc thông tin tài chính" },
  { value: "IMPERSONATION", label: "Giả mạo danh tính", hint: "Mạo danh cá nhân hoặc tổ chức" },
  { value: "COPYRIGHT", label: "Vi phạm bản quyền", hint: "Sử dụng tác phẩm không có quyền" },
  { value: "MISINFORMATION", label: "Thông tin sai lệch", hint: "Tin giả gây hiểu nhầm nghiêm trọng" },
  { value: "SELF_HARM", label: "Tự gây hại", hint: "Khuyến khích hoặc hướng dẫn tự làm hại" },
  { value: "ILLEGAL_CONTENT", label: "Nội dung bất hợp pháp", hint: "Vi phạm pháp luật hiện hành" },
  { value: "OTHER", label: "Lý do khác", hint: "Mô tả chi tiết ở ô bên dưới" },
];

export const ENFORCEMENT_LABELS: Record<string, string> = {
  WARNING: "Cảnh báo chính thức",
  VISIBILITY_RESTRICTION: "Giới hạn hiển thị nội dung",
  CONTENT_REMOVAL: "Gỡ bỏ nội dung",
  COMMENT_RESTRICTION: "Hạn chế bình luận",
  MESSAGING_RESTRICTION: "Hạn chế nhắn tin",
  TEMPORARY_SUSPENSION: "Tạm khóa tài khoản",
  PERMANENT_SUSPENSION: "Khóa vĩnh viễn tài khoản",
};

export interface MutedUserItem {
  id: string;
  username: string;
  display_name: string;
  avatar_url?: string | null;
  is_verified: boolean;
  mute_posts: boolean;
  mute_stories: boolean;
  mute_notifications: boolean;
  created_at: string;
}

export interface RestrictedUserItem {
  id: string;
  username: string;
  display_name: string;
  avatar_url?: string | null;
  is_verified: boolean;
  restrict_comments: boolean;
  restrict_messages: boolean;
  restrict_interactions: boolean;
  reason?: string | null;
  created_at: string;
}

export interface SafetyRelationship {
  target_user_id: string;
  is_blocked: boolean;
  is_blocked_by_target: boolean;
  is_muted: boolean;
  is_restricted: boolean;
}

export interface ReportItem {
  id: string;
  target_type: string;
  target_id: string;
  category: string;
  description?: string | null;
  status: string;
  priority: string;
  duplicate_count: number;
  resolution_decision?: string | null;
  resolution_note?: string | null;
  resolved_at?: string | null;
  created_at: string;
}

export interface ReportEvidenceItem {
  id: string;
  report_id: string;
  evidence_type: string;
  snapshot_json: Record<string, unknown>;
  signed_url: string;
  retention_until?: string | null;
  created_at: string;
}

export interface AdminReportDetail {
  id: string;
  reporter_id?: string | null;
  reporter_username?: string | null;
  target_type: string;
  target_id: string;
  target_owner_id?: string | null;
  target_owner_username?: string | null;
  target_preview?: string | null;
  category: string;
  description?: string | null;
  status: string;
  priority: string;
  assigned_moderator_id?: string | null;
  duplicate_count: number;
  internal_notes?: string | null;
  resolution_decision?: string | null;
  resolution_note?: string | null;
  evidence: ReportEvidenceItem[];
  resolved_at?: string | null;
  created_at: string;
}

export interface UserViolationItem {
  id: string;
  user_id: string;
  enforcement_level: string;
  target_type?: string | null;
  target_id?: string | null;
  reason: string;
  evidence_ref?: string | null;
  starts_at: string;
  ends_at?: string | null;
  status: string;
  appeal_eligible: boolean;
  created_at: string;
}

export interface AccountSafetyStatus {
  account_status: string;
  suspended_until?: string | null;
  active_enforcements: UserViolationItem[];
  violation_history: UserViolationItem[];
  reports_submitted_count: number;
  appeals_count: number;
}

export interface AppealReviewItem {
  id: string;
  reviewer_id?: string | null;
  decision: string;
  decision_note: string;
  restored_target: boolean;
  restored_account: boolean;
  created_at: string;
}

export interface AppealItem {
  id: string;
  user_id: string;
  violation_id?: string | null;
  report_id?: string | null;
  target_type: string;
  target_id?: string | null;
  reason_code: string;
  explanation: string;
  evidence_urls_json: string[];
  status: string;
  original_moderator_id?: string | null;
  reviews: AppealReviewItem[];
  resolved_at?: string | null;
  created_at: string;
}

export interface CopyrightComplaintItem {
  id: string;
  claimant_id?: string | null;
  target_type: string;
  target_id?: string | null;
  content_url: string;
  work_title: string;
  ownership_statement: string;
  evidence_details?: string | null;
  status: string;
  resolution_note?: string | null;
  decision_history_json: { status: string; actor_id?: string; note: string; at: string }[];
  created_at: string;
}

export interface CommunityPolicyItem {
  id: string;
  policy_code: string;
  version: string;
  title: string;
  category: string;
  description: string;
  severity_default: string;
}

export interface ModerationTaskItem {
  id: string;
  target_type: string;
  target_id: string;
  target_owner_id?: string | null;
  report_id?: string | null;
  source: string;
  status: string;
  priority: string;
  risk_level: string;
  risk_score: number;
  internal_notes?: string | null;
  latest_result?: {
    result_id: string;
    decision: string;
    category: string;
    confidence: number;
    severity: string;
    risk_score: number;
    detection_source: string;
    recommended_action: string;
    provider_name?: string | null;
    model_version?: string | null;
    policy_version: string;
    cost_usd: number;
    fallback_used: boolean;
    explanation?: string | null;
  } | null;
  created_at: string;
}

export interface ModerationOverview {
  total_reports: number;
  pending_reports: number;
  under_review_reports: number;
  high_priority_reports: number;
  closed_reports: number;
  removed_content_count: number;
  restricted_accounts_count: number;
  pending_appeals: number;
  pending_copyright_complaints: number;
  spam_events_24h: number;
  pending_tasks: number;
  ai_metrics: {
    total_analyzed: number;
    by_decision: Record<string, number>;
    by_severity: Record<string, number>;
    false_positive_count: number;
    false_negative_count: number;
    fallback_count: number;
    total_cost_usd: number;
    avg_latency_ms: number;
    model_versions: string[];
    policy_versions: string[];
  };
}

export interface SpamEventItem {
  id: string;
  user_id?: string | null;
  event_type: string;
  severity: string;
  risk_score: number;
  action_taken: string;
  signals_json: Record<string, unknown>;
  created_at: string;
}

export interface ModerationAuditItem {
  id: string;
  actor_id?: string | null;
  actor_role: string;
  action: string;
  target_type: string;
  target_id: string;
  diff_json: Record<string, unknown>;
  reason?: string | null;
  created_at: string;
}

export interface UserSafetyAdminSummary {
  user_id: string;
  username: string;
  display_name: string;
  status: string;
  role: string;
  suspended_until?: string | null;
  active_restrictions: string[];
  violations: UserViolationItem[];
  reports_against_count: number;
  appeals_count: number;
}

export async function blockUser(userId: string) {
  return apiFetch<{ blocked: boolean }>(`/users/${userId}/block`, { method: "POST" });
}

export async function unblockUser(userId: string) {
  return apiFetch<{ blocked: boolean }>(`/users/${userId}/block`, { method: "DELETE" });
}

export async function listBlockedUsers() {
  return apiFetch<UserSummary[]>("/users/me/blocked");
}

export async function muteUser(
  userId: string,
  options: { mute_posts: boolean; mute_stories: boolean; mute_notifications: boolean }
) {
  return apiFetch<{ muted: boolean }>(`/users/${userId}/mute`, {
    method: "POST",
    body: JSON.stringify(options),
  });
}

export async function unmuteUser(userId: string) {
  return apiFetch<{ muted: boolean }>(`/users/${userId}/mute`, { method: "DELETE" });
}

export async function listMutedUsers() {
  return apiFetch<MutedUserItem[]>("/users/me/muted");
}

export async function restrictUser(
  userId: string,
  options: {
    restrict_comments: boolean;
    restrict_messages: boolean;
    restrict_interactions: boolean;
    reason?: string;
  }
) {
  return apiFetch<{ restricted: boolean }>(`/users/${userId}/restrict`, {
    method: "POST",
    body: JSON.stringify(options),
  });
}

export async function unrestrictUser(userId: string) {
  return apiFetch<{ restricted: boolean }>(`/users/${userId}/restrict`, { method: "DELETE" });
}

export async function listRestrictedUsers() {
  return apiFetch<RestrictedUserItem[]>("/users/me/restricted");
}

export async function getSafetyRelationship(userId: string) {
  return apiFetch<SafetyRelationship>(`/users/${userId}/safety-status`);
}

export async function submitSafetyReport(payload: {
  target_type: ReportTargetType;
  target_id: string;
  category: ReportCategory;
  description?: string;
  evidence_urls?: string[];
}) {
  return apiFetch<ReportItem>("/reports", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listMyReports() {
  return apiFetch<ReportItem[]>("/reports/me");
}

export async function getAccountSafetyStatus() {
  return apiFetch<AccountSafetyStatus>("/users/me/account-safety-status");
}

export async function listMyAppeals() {
  return apiFetch<AppealItem[]>("/appeals/me");
}

export async function submitAppeal(payload: {
  violation_id?: string;
  report_id?: string;
  target_type: string;
  target_id?: string;
  reason_code: string;
  explanation: string;
  evidence_urls?: string[];
}) {
  return apiFetch<AppealItem>("/appeals", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listCommunityPolicies() {
  return apiFetch<CommunityPolicyItem[]>("/safety/policies");
}

export async function submitCopyrightComplaint(payload: {
  target_type: string;
  target_id?: string;
  content_url: string;
  work_title: string;
  ownership_statement: string;
  evidence_details?: string;
}) {
  return apiFetch<CopyrightComplaintItem>("/copyright/complaints", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listMyCopyrightComplaints() {
  return apiFetch<CopyrightComplaintItem[]>("/copyright/complaints/me");
}
