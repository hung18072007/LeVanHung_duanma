import { apiFetch, type HashtagOut, type PostOut } from "@/lib/api-client";

export type SearchScopeType =
  | "all"
  | "users"
  | "creators"
  | "posts"
  | "videos"
  | "images"
  | "hashtags"
  | "comments";

export type SearchSortMode = "relevant" | "recent" | "viewed" | "liked";
export type TrendingWindow = "1h" | "6h" | "24h" | "7d";

export interface SearchUserItem {
  id: string;
  username: string;
  display_name: string;
  full_name?: string | null;
  bio: string;
  creator_category?: string | null;
  avatar_url?: string | null;
  is_verified: boolean;
  followers_count: number;
  mutual_followers_count: number;
  following_status: "NONE" | "PENDING" | "ACCEPTED";
  relevance_score: number;
}

export interface SearchCommentItem {
  id: string;
  post_id: string;
  content: string;
  likes_count: number;
  author_username: string;
  author_display_name: string;
  author_avatar_url?: string | null;
  created_at: string;
}

export interface GlobalSearchResponse {
  query: string;
  normalized_query: string;
  search_type: string;
  sort: string;
  took_ms: number;
  users: SearchUserItem[];
  posts: PostOut[];
  videos: PostOut[];
  images: PostOut[];
  hashtags: HashtagOut[];
  comments: SearchCommentItem[];
  next_cursor?: string | null;
  has_more: boolean;
}

export interface SearchSuggestionsResponse {
  query: string;
  users: {
    id: string;
    username: string;
    display_name: string;
    avatar_url?: string | null;
    is_verified: boolean;
  }[];
  hashtags: {
    tag: string;
    display_tag: string;
    posts_count: number;
  }[];
  recent_history: string[];
  popular_queries: string[];
}

export interface SearchHistoryItem {
  id: string;
  query_text: string;
  search_type: string;
  result_count: number;
  created_at: string;
}

export interface HashtagDetail {
  id: string;
  tag: string;
  display_tag: string;
  posts_count: number;
  trend_score: number;
  is_trending: boolean;
  is_following: boolean;
  related_hashtags: HashtagOut[];
}

export interface TrendingCreator {
  id: string;
  username: string;
  display_name: string;
  creator_category?: string | null;
  avatar_url?: string | null;
  is_verified: boolean;
  followers_count: number;
  recent_engagement: number;
  following_status: "NONE" | "PENDING" | "ACCEPTED";
}

export interface TrendingTopic {
  topic: string;
  posts_count: number;
  engagement_sum: number;
  is_trending: boolean;
}

export interface TrendingBundle {
  window: TrendingWindow;
  has_sufficient_data: boolean;
  label: string;
  videos: PostOut[];
  posts: PostOut[];
  hashtags: HashtagOut[];
  creators: TrendingCreator[];
  topics: TrendingTopic[];
}

export interface ExploreFeedBundle {
  trending_videos: PostOut[];
  trending_hashtags: HashtagOut[];
  popular_creators: TrendingCreator[];
  recommended_videos: PostOut[];
  recommended_posts: PostOut[];
  suggested_accounts: TrendingCreator[];
  topics_for_you: TrendingTopic[];
  recently_popular: PostOut[];
  next_cursor?: string | null;
  has_more: boolean;
}

export interface UserInterests {
  preferred_topics: string[];
  hidden_topics: string[];
  hidden_post_ids: string[];
  hidden_creator_ids: string[];
  language_preference: string;
}

export async function globalSearch(
  params: {
    q: string;
    type?: SearchScopeType;
    sort?: SearchSortMode;
    verified_only?: boolean;
    category?: string;
    days?: number;
    cursor?: string | null;
    limit?: number;
  },
  signal?: AbortSignal
) {
  const sp = new URLSearchParams();
  sp.set("q", params.q);
  if (params.type) sp.set("type", params.type);
  if (params.sort) sp.set("sort", params.sort);
  if (params.verified_only) sp.set("verified_only", "true");
  if (params.category?.trim()) sp.set("category", params.category.trim());
  if (params.days && params.days > 0) sp.set("days", String(params.days));
  if (params.cursor) sp.set("cursor", params.cursor);
  if (params.limit) sp.set("limit", String(params.limit));
  return apiFetch<GlobalSearchResponse>(`/search?${sp.toString()}`, { signal });
}

export async function getSearchSuggestions(q: string, signal?: AbortSignal) {
  return apiFetch<SearchSuggestionsResponse>(
    `/search/suggestions?q=${encodeURIComponent(q)}&limit=8`,
    { signal }
  );
}

export async function trackSearchClick(payload: {
  query: string;
  target_type: "USER" | "POST" | "VIDEO" | "IMAGE" | "HASHTAG" | "COMMENT";
  target_id: string;
  position: number;
  from_autocomplete?: boolean;
}) {
  return apiFetch<{ recorded: boolean }>("/search/clicks", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listSearchHistory() {
  return apiFetch<SearchHistoryItem[]>("/users/me/search-history");
}

export async function deleteSearchHistoryItem(id: string) {
  return apiFetch<{ deleted: boolean }>(`/users/me/search-history/${id}`, {
    method: "DELETE",
  });
}

export async function clearSearchHistory() {
  return apiFetch<{ cleared: boolean }>("/users/me/search-history", { method: "DELETE" });
}

export async function getHashtagDetail(tag: string) {
  return apiFetch<HashtagDetail>(`/hashtags/${encodeURIComponent(tag)}`);
}

export async function listHashtagPosts(tag: string, sort: "top" | "recent" = "top", limit = 24) {
  return apiFetch<PostOut[]>(
    `/hashtags/${encodeURIComponent(tag)}/posts?sort=${sort}&limit=${limit}`
  );
}

export async function followHashtag(tag: string, follow: boolean) {
  return apiFetch<{ following: boolean }>(`/hashtags/${encodeURIComponent(tag)}/follow`, {
    method: follow ? "POST" : "DELETE",
  });
}

export async function getExploreBundle(window: TrendingWindow = "24h", cursor?: string | null) {
  const sp = new URLSearchParams({ window, limit: "12" });
  if (cursor) sp.set("cursor", cursor);
  return apiFetch<ExploreFeedBundle>(`/explore?${sp.toString()}`);
}

export async function getExploreTrending(window: TrendingWindow = "24h") {
  return apiFetch<TrendingBundle>(`/explore/trending?window=${window}&limit=12`);
}

export async function getExploreRecommended(
  postType?: "VIDEO" | "IMAGE" | "TEXT",
  cursor?: string | null
) {
  const sp = new URLSearchParams({ limit: "16" });
  if (postType) sp.set("post_type", postType);
  if (cursor) sp.set("cursor", cursor);
  return apiFetch<PostOut[]>(`/explore/recommended?${sp.toString()}`);
}

export async function getMyInterests() {
  return apiFetch<UserInterests>("/users/me/interests");
}

export async function updateMyInterests(payload: {
  preferred_topics?: string[];
  hidden_topics?: string[];
  reset?: boolean;
}) {
  return apiFetch<UserInterests>("/users/me/interests", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function submitRecommendationFeedback(
  postId: string,
  payload: {
    feedback_type: "NOT_INTERESTED" | "HIDE" | "HIDE_TOPIC" | "MORE_LIKE_THIS";
    topic?: string;
    reason?: string;
  }
) {
  return apiFetch<UserInterests>(`/recommendations/${postId}/feedback`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
