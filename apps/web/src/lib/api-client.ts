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

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export async function apiFetch<T>(
  path: string,
  init?: RequestInit
): Promise<ApiResponse<T>> {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
  const res = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  return (await res.json()) as ApiResponse<T>;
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
