import { API_BASE, apiFetch, getStoredTokens, type AuthTokenOut } from "@/lib/api-client";

export type InteractionAudience = "EVERYONE" | "FOLLOWERS" | "FOLLOWING" | "MUTUAL" | "NOBODY";
export type FollowAudience = "EVERYONE" | "NOBODY";
export type ContentVisibility = "PUBLIC" | "FOLLOWERS" | "PRIVATE";

export interface ExtendedPrivacySettingsOut {
  is_private_account: boolean;
  who_can_comment: InteractionAudience;
  who_can_message: InteractionAudience;
  who_can_mention: InteractionAudience;
  who_can_tag: InteractionAudience;
  who_can_follow: FollowAudience;
  who_can_add_to_group: InteractionAudience;
  show_liked_posts: boolean;
  show_online_status: boolean;
  show_activity_status: boolean;
  show_followers_list: boolean;
  show_following_list: boolean;
  allow_profile_discovery: boolean;
  default_post_visibility: ContentVisibility;
  allow_ai_memory: boolean;
  allow_personalized_feed: boolean;
}

export interface ExtendedAuthSessionOut {
  id: string;
  device_info?: string | null;
  device_label?: string | null;
  user_agent?: string | null;
  ip_address?: string | null;
  mfa_verified?: boolean;
  created_at: string;
  last_used_at?: string | null;
  expires_at: string;
  is_current: boolean;
  is_active: boolean;
}

export interface MfaStatusOut {
  is_enabled: boolean;
  enabled_at?: string | null;
  last_verified_at?: string | null;
  recovery_codes_remaining: number;
}

export interface MfaSetupOut {
  secret: string;
  otpauth_uri: string;
  issuer: string;
}

export interface MfaVerifySetupOut {
  enabled: boolean;
  recovery_codes: string[];
}

export interface ChangeEmailResponse {
  verification_sent: boolean;
  new_email: string;
  expires_at: string;
  dev_otp_preview?: string | null;
}

export interface SecurityEventOut {
  id: string;
  event_type: string;
  severity: string;
  outcome: string;
  device_summary?: string | null;
  ip_address?: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface DataExportOut {
  id: string;
  status: string;
  includes: string[];
  file_size_bytes?: number | null;
  download_url?: string | null;
  expires_at?: string | null;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface DataDeletionJobOut {
  id: string;
  subsystem: string;
  status: string;
  records_affected: number;
  detail?: string | null;
  completed_at?: string | null;
}

export interface AccountDeletionStatusOut {
  id: string;
  status: string;
  reason?: string | null;
  grace_period_ends_at: string;
  cancelled_at?: string | null;
  completed_at?: string | null;
  created_at: string;
  jobs: DataDeletionJobOut[];
}

export interface RetentionPolicyOut {
  policy_key: string;
  data_category: string;
  purpose: string;
  retention_days: number;
  data_owner: string;
  access_policy: string;
  deletion_mechanism: string;
  legal_hold_exempt: boolean;
  updated_at: string;
}

export interface PrivacyAuditLogOut {
  id: string;
  actor_id?: string | null;
  target_id: string;
  action: string;
  outcome: string;
  request_id?: string | null;
  ip_address?: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface AIPrivacySummaryOut {
  allow_ai_memory: boolean;
  allow_personalized_feed: boolean;
  threads_count: number;
  messages_count: number;
  memories_count: number;
  agent_tasks_count: number;
}

export interface FollowRequestItemOut {
  follower: {
    id: string;
    username: string;
    display_name: string;
    avatar_url?: string | null;
    is_verified: boolean;
  };
  requested_at: string;
}

export async function getExtendedPrivacy() {
  return apiFetch<ExtendedPrivacySettingsOut>("/users/me/privacy", { cache: "no-store" });
}

export async function updateExtendedPrivacy(patch: Partial<ExtendedPrivacySettingsOut>) {
  return apiFetch<ExtendedPrivacySettingsOut>("/users/me/privacy", {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export async function listFollowRequests() {
  return apiFetch<FollowRequestItemOut[]>("/users/me/follow-requests", { cache: "no-store" });
}

export async function resolveFollowRequest(followerId: string, approve: boolean) {
  return apiFetch<{ resolved: boolean; approved: boolean }>(
    `/users/me/follow-requests/${followerId}/${approve ? "approve" : "reject"}`,
    { method: "POST" }
  );
}

export async function getMfaStatus() {
  return apiFetch<MfaStatusOut>("/users/me/mfa", { cache: "no-store" });
}

export async function setupMfa(password?: string) {
  return apiFetch<MfaSetupOut>("/users/me/mfa/setup", {
    method: "POST",
    body: JSON.stringify({ password: password || null }),
  });
}

export async function verifyMfaSetup(code: string) {
  return apiFetch<MfaVerifySetupOut>("/users/me/mfa/verify", {
    method: "POST",
    body: JSON.stringify({ code }),
  });
}

export async function disableMfa(password: string | undefined, code: string) {
  return apiFetch<{ disabled: boolean }>("/users/me/mfa", {
    method: "DELETE",
    body: JSON.stringify({ password: password || null, code }),
  });
}

export async function regenerateRecoveryCodes(password: string | undefined, code: string) {
  return apiFetch<{ recovery_codes: string[] }>("/users/me/mfa/recovery-codes/regenerate", {
    method: "POST",
    body: JSON.stringify({ password: password || null, code }),
  });
}

export async function verifyLoginMfaChallenge(challenge_token: string, code: string) {
  return apiFetch<AuthTokenOut>("/auth/mfa/verify", {
    method: "POST",
    body: JSON.stringify({ challenge_token, code }),
  });
}

export async function reactivateAccount(payload: {
  email_or_username: string;
  password: string;
  mfa_code?: string;
}) {
  return apiFetch<AuthTokenOut>("/auth/reactivate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function revokeAllOtherSessions(keep_current = true) {
  return apiFetch<{ revoked_count: number }>("/users/me/sessions/revoke-all", {
    method: "POST",
    body: JSON.stringify({ keep_current }),
  });
}

export async function requestEmailChange(current_password: string, new_email: string) {
  return apiFetch<ChangeEmailResponse>("/users/me/change-email", {
    method: "POST",
    body: JSON.stringify({ current_password, new_email }),
  });
}

export async function verifyEmailChange(token: string) {
  return apiFetch<{ email: string }>("/users/me/change-email/verify", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export async function changeUsername(current_password: string, new_username: string) {
  return apiFetch<{ username: string }>("/users/me/change-username", {
    method: "POST",
    body: JSON.stringify({ current_password, new_username }),
  });
}

export async function listSecurityEvents() {
  return apiFetch<SecurityEventOut[]>("/users/me/security-events", { cache: "no-store" });
}

export async function listDataExports() {
  return apiFetch<DataExportOut[]>("/users/me/data-export", { cache: "no-store" });
}

export async function createDataExport(include_sections: string[]) {
  return apiFetch<DataExportOut>("/users/me/data-export", {
    method: "POST",
    body: JSON.stringify({ include_sections }),
  });
}

export async function deleteDataExport(exportId: string) {
  return apiFetch<{ deleted: boolean }>(`/users/me/data-export/${exportId}`, {
    method: "DELETE",
  });
}

export async function downloadExportArchive(downloadUrl: string, exportId: string) {
  const { access } = getStoredTokens();
  const resolved = downloadUrl.startsWith("http")
    ? downloadUrl
    : `${API_BASE}${downloadUrl.replace(/^\/api\/v1/, "")}`;
  const res = await fetch(resolved, {
    credentials: "include",
    headers: access ? { Authorization: `Bearer ${access}` } : {},
  });
  if (!res.ok) {
    throw new Error("Không thể tải tệp xuất dữ liệu.");
  }
  const blob = await res.blob();
  const objectUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objectUrl;
  a.download = `vyro-data-export-${exportId}.json`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(objectUrl);
}

export async function deactivateAccountWithReauth(password?: string) {
  return apiFetch<{ deactivated: boolean }>("/users/me/deactivation", {
    method: "POST",
    body: JSON.stringify({ password: password || null }),
  });
}

export async function getDeletionStatus() {
  return apiFetch<AccountDeletionStatusOut | null>("/users/me/deletion", { cache: "no-store" });
}

export async function requestAccountDeletion(payload: {
  password?: string;
  confirmation: string;
  reason?: string;
}) {
  return apiFetch<AccountDeletionStatusOut>("/users/me/deletion", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function cancelAccountDeletion() {
  return apiFetch<AccountDeletionStatusOut>("/users/me/deletion/cancel", {
    method: "POST",
  });
}

export async function getAiPrivacySummary() {
  return apiFetch<AIPrivacySummaryOut>("/users/me/ai-privacy", { cache: "no-store" });
}

export async function deleteAllAiData() {
  return apiFetch<{ deleted_records: number }>("/users/me/ai-data", {
    method: "DELETE",
  });
}

export async function listRetentionPolicies() {
  return apiFetch<RetentionPolicyOut[]>("/users/me/retention-policies", { cache: "no-store" });
}

export async function listMyPrivacyAuditLogs() {
  return apiFetch<PrivacyAuditLogOut[]>("/users/me/privacy-audit-logs", { cache: "no-store" });
}
