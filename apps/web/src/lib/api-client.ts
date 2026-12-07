export interface ApiMeta {
  request_id: string;
  next_cursor?: string | null;
  has_more?: boolean | null;
}

export interface ApiErrorDetail {
  code: string;
  message: string;
  details?: Record<string, unknown> | null;
}

export interface ApiResponse<T> {
  success: boolean;
  data: T | null;
  error: ApiErrorDetail | null;
  meta: ApiMeta;
}

export interface PublicMediaLimits {
  video_max_size_mb: number;
  video_max_duration_sec: number;
  video_max_height: number;
  image_max_size_mb: number;
  image_max_per_post: number;
  allowed_video_mimes: string[];
  allowed_image_mimes: string[];
  chunk_size_bytes: number;
}

export interface UserSummary {
  id: string;
  username: string;
  display_name: string;
  avatar_url?: string | null;
  is_verified: boolean;
  role?: string;
}

export interface AuthTokenOut {
  access_token: string;
  token_type: string;
  expires_in: number;
  refresh_token?: string | null;
  user: UserSummary;
}

export interface UserProfileOut {
  id: string;
  username: string;
  full_name?: string | null;
  display_name: string;
  bio: string;
  creator_category?: string | null;
  website_url?: string | null;
  avatar_url?: string | null;
  cover_url?: string | null;
  is_verified: boolean;
  is_private_account: boolean;
  followers_count: number;
  following_count: number;
  posts_count: number;
  likes_received_count: number;
  following_status: "NONE" | "PENDING" | "ACCEPTED";
  is_followed_by: boolean;
  is_blocked: boolean;
  is_muted?: boolean;
  is_restricted?: boolean;
  is_own_profile: boolean;
}

export interface PostMediaOut {
  media_id: string;
  media_kind: string;
  sort_order: number;
  alt_text?: string | null;
  hls_manifest_url?: string | null;
  mp4_fallback_url?: string | null;
  public_url?: string | null;
  thumbnail_url?: string | null;
  width?: number | null;
  height?: number | null;
  duration_ms?: number | null;
}

export interface PostOut {
  id: string;
  post_type: "VIDEO" | "IMAGE" | "TEXT" | "MIXED";
  caption: string;
  visibility: string;
  status?: string;
  allow_comments: boolean;
  is_sponsored?: boolean;
  views_count: number;
  likes_count: number;
  comments_count: number;
  shares_count: number;
  bookmarks_count: number;
  published_at: string;
  updated_at?: string | null;
  author: UserSummary;
  media: PostMediaOut[];
  hashtags: string[];
  is_liked: boolean;
  is_bookmarked: boolean;
  is_following_author: boolean;
}

export interface CommentOut {
  id: string;
  post_id: string;
  parent_comment_id?: string | null;
  reply_to_user_id?: string | null;
  content: string;
  likes_count: number;
  replies_count: number;
  is_pinned: boolean;
  is_liked: boolean;
  created_at: string;
  updated_at?: string | null;
  author: UserSummary;
}

export interface FollowStatusOut {
  following_status: "NONE" | "PENDING" | "ACCEPTED";
  is_followed_by: boolean;
  followers_count: number;
  following_count: number;
}

export interface PostViewOut {
  counted: boolean;
  views_count: number;
}

export interface ShareLinkOut {
  post_id: string;
  share_url: string;
  shares_count: number;
}

export interface InteractionCountOut {
  active: boolean;
  count: number;
}

export interface HashtagOut {
  tag: string;
  display_tag: string;
  posts_count: number;
  trend_score: number;
}

export interface SearchResultOut {
  users: UserSummary[];
  posts: PostOut[];
  hashtags: HashtagOut[];
}

export interface PrivacySettingsOut {
  is_private_account: boolean;
  who_can_comment: "EVERYONE" | "FOLLOWERS" | "NO_ONE";
  who_can_message: "EVERYONE" | "FOLLOWERS" | "MUTUAL" | "NO_ONE";
  show_liked_posts: boolean;
  show_online_status: boolean;
  allow_ai_memory: boolean;
  allow_personalized_feed: boolean;
}

export interface AuthSessionOut {
  id: string;
  device_info?: string | null;
  user_agent?: string | null;
  ip_address?: string | null;
  created_at: string;
  last_used_at?: string | null;
  expires_at: string;
  is_current: boolean;
  is_active: boolean;
}

export interface SecurityOverviewOut {
  email: string;
  email_verified: boolean;
  has_password: boolean;
  role: string;
  permissions: string[];
  active_sessions_count: number;
  oauth_providers: string[];
  last_login_at?: string | null;
}

export interface MediaVariantOut {
  variant_type: string;
  mime_type: string;
  file_size: number;
  width?: number | null;
  height?: number | null;
  bitrate_kbps?: number | null;
  codec?: string | null;
  url?: string | null;
}

export interface MediaStatusOut {
  media_id: string;
  media_kind: string;
  status:
    | "INITIATED"
    | "UPLOADING"
    | "QUEUED"
    | "PROCESSING"
    | "READY"
    | "FAILED"
    | "REJECTED"
    | "DELETED";
  visibility?: "PUBLIC" | "PRIVATE";
  scan_status?: string;
  progress_pct: number;
  size_bytes?: number;
  hls_manifest_url?: string | null;
  mp4_fallback_url?: string | null;
  public_url?: string | null;
  thumbnail_url?: string | null;
  duration_ms?: number | null;
  width?: number | null;
  height?: number | null;
  aspect_ratio?: string | null;
  variant_items?: MediaVariantOut[];
  failure_reason?: string | null;
}

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api/v1";

const TOKEN_KEY = "vyro_access_token";
const REFRESH_KEY = "vyro_refresh_token";

export function getStoredTokens() {
  if (typeof window === "undefined") return { access: null, refresh: null };
  return {
    access: window.localStorage.getItem(TOKEN_KEY),
    refresh: window.localStorage.getItem(REFRESH_KEY),
  };
}

export function setStoredTokens(access: string | null, refresh?: string | null) {
  if (typeof window === "undefined") return;
  if (access) window.localStorage.setItem(TOKEN_KEY, access);
  else window.localStorage.removeItem(TOKEN_KEY);
  if (refresh !== undefined) {
    if (refresh) window.localStorage.setItem(REFRESH_KEY, refresh);
    else window.localStorage.removeItem(REFRESH_KEY);
  }
}

export async function apiFetch<T>(
  path: string,
  init?: RequestInit & { skipAuthRetry?: boolean }
): Promise<ApiResponse<T>> {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const { access } = getStoredTokens();
  const headers: Record<string, string> = {
    ...(init?.body instanceof FormData || init?.body instanceof Blob || init?.body instanceof ArrayBuffer
      ? {}
      : { "Content-Type": "application/json" }),
    ...(access ? { Authorization: `Bearer ${access}` } : {}),
    ...((init?.headers as Record<string, string> | undefined) ?? {}),
  };

  const res = await fetch(url, {
    ...init,
    credentials: "include",
    headers,
  });

  if (res.status === 401 && !init?.skipAuthRetry) {
    const refreshed = await tryRefreshToken();
    if (refreshed) {
      return apiFetch<T>(path, { ...init, skipAuthRetry: true });
    }
  }

  try {
    return (await res.json()) as ApiResponse<T>;
  } catch {
    return {
      success: false,
      data: null,
      error: {
        code: `HTTP_${res.status}`,
        message: "Máy chủ trả về phản hồi không hợp lệ.",
      },
      meta: { request_id: "client-fallback" },
    };
  }
}

let refreshInFlight: Promise<boolean> | null = null;

async function tryRefreshToken(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;

  refreshInFlight = (async () => {
    const { refresh } = getStoredTokens();
    if (!refresh) return false;
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
      });
      const body = (await res.json()) as ApiResponse<AuthTokenOut>;
      if (body.success && body.data) {
        setStoredTokens(body.data.access_token, body.data.refresh_token);
        return true;
      }
    } catch {
      // fallthrough
    }
    setStoredTokens(null, null);
    return false;
  })();

  try {
    return await refreshInFlight;
  } finally {
    refreshInFlight = null;
  }
}

export async function fetchPublicMediaLimits(): Promise<PublicMediaLimits | null> {
  try {
    const res = await apiFetch<PublicMediaLimits>("/system/public-config", {
      cache: "no-store",
    });
    return res.success ? res.data : null;
  } catch {
    return null;
  }
}
