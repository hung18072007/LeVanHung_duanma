"use client";

import { Flag, Heart, Pin, Reply, Send, ShoppingBag, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { HlsVideoPlayer } from "@/components/feed/HlsVideoPlayer";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { apiFetch, type CommentOut, type PostOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

interface PostProductTag {
  post_id: string;
  product_id: string;
  product_title: string;
  price_amount: number;
  external_or_shop_url: string;
}

export default function PostDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const [post, setPost] = useState<PostOut | null>(null);
  const [productTags, setProductTags] = useState<PostProductTag[]>([]);
  const [orderNotice, setOrderNotice] = useState<string | null>(null);
  const [comments, setComments] = useState<CommentOut[]>([]);
  const [repliesByParent, setRepliesByParent] = useState<Record<string, CommentOut[]>>({});
  const [replyTo, setReplyTo] = useState<CommentOut | null>(null);
  const [commentText, setCommentText] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reportOpen, setReportOpen] = useState(false);
  const [reportReason, setReportReason] = useState("SPAM");
  const [reportDesc, setReportDesc] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [pRes, cRes, tagRes] = await Promise.all([
      apiFetch<PostOut>(`/posts/${params.id}`),
      apiFetch<CommentOut[]>(`/posts/${params.id}/comments?limit=50`),
      apiFetch<PostProductTag[]>(`/posts/${params.id}/product-tags`),
    ]);
    if (!pRes.success || !pRes.data) {
      setError(pRes.error?.message || "Không tìm thấy bài viết.");
      setLoading(false);
      return;
    }
    setPost(pRes.data);
    setComments(cRes.success && cRes.data ? cRes.data : []);
    setProductTags(tagRes.success && tagRes.data ? tagRes.data : []);
    setLoading(false);
  }, [params.id]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const loadReplies = async (parentId: string) => {
    const res = await apiFetch<CommentOut[]>(
      `/posts/${params.id}/comments?parent_id=${parentId}&limit=50`
    );
    if (res.success && res.data) {
      setRepliesByParent((prev) => ({ ...prev, [parentId]: res.data! }));
    }
  };

  const handleSubmitComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!post || !commentText.trim() || !user) return;
    const res = await apiFetch<CommentOut>(`/posts/${post.id}/comments`, {
      method: "POST",
      body: JSON.stringify({
        content: commentText.trim(),
        parent_comment_id: replyTo?.id ?? null,
      }),
    });
    if (res.success && res.data) {
      setCommentText("");
      if (replyTo) {
        const rootId = replyTo.parent_comment_id ?? replyTo.id;
        await loadReplies(rootId);
        setReplyTo(null);
      } else {
        setComments((prev) => [res.data!, ...prev]);
      }
      setPost((p) => (p ? { ...p, comments_count: p.comments_count + 1 } : p));
    }
  };

  const handleDeletePost = async () => {
    if (!post) return;
    const res = await apiFetch(`/posts/${post.id}`, { method: "DELETE" });
    if (res.success) router.push("/feed");
  };

  const handlePinComment = async (commentId: string) => {
    const res = await apiFetch<CommentOut>(`/comments/${commentId}/pin`, { method: "POST" });
    if (res.success) void loadData();
  };

  const handleBuyProduct = async (productId: string) => {
    if (!post) return;
    setOrderNotice(null);
    const res = await apiFetch<{ id: string; status: string }>("/commerce/orders", {
      method: "POST",
      headers: { "Idempotency-Key": `order-${productId}-${Date.now()}` },
      body: JSON.stringify({ product_id: productId, post_id: post.id, quantity: 1 }),
    });
    if (!res.success || !res.data) {
      setOrderNotice(res.error?.message || "Không thể đặt hàng bằng Ví VYRO.");
      return;
    }
    setOrderNotice(`Đã thanh toán thành công đơn hàng (${res.data.status})!`);
  };

  const handleReportSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!post) return;
    await apiFetch(`/posts/${post.id}/report`, {
      method: "POST",
      body: JSON.stringify({ reason_code: reportReason, description: reportDesc }),
    });
    setReportOpen(false);
    setReportDesc("");
  };

  if (loading) {
    return (
      <AppShell activeNav="feed">
        <div className="mx-auto max-w-5xl p-6">
          <div className="h-[520px] rounded-3xl bg-surface animate-pulse" />
        </div>
      </AppShell>
    );
  }

  if (error || !post) {
    return (
      <AppShell activeNav="feed">
        <div className="mx-auto max-w-xl p-8 text-center">
          <p className="text-red-300">{error || "Bài viết không tồn tại."}</p>
          <Link href="/feed" className="mt-4 inline-block">
            <Button variant="secondary">Quay lại Bảng tin</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  const isAuthor = user?.id === post.author.id;
  const hasVisualMedia =
    (post.post_type === "VIDEO" && Boolean(post.media[0])) ||
    (post.post_type === "IMAGE" && post.media.length > 0);

  return (
    <AppShell activeNav="feed">
      <div className={hasVisualMedia ? "mx-auto max-w-6xl p-4 lg:p-6" : "mx-auto max-w-3xl p-4 lg:p-6"}>
        <div className="grid gap-6 lg:grid-cols-12 rounded-3xl border vyro-border bg-surface overflow-hidden">
          {hasVisualMedia && (
            <div className="lg:col-span-7 bg-black min-h-[360px] flex items-center justify-center">
              {post.post_type === "VIDEO" && post.media[0] ? (
                <div className="h-[72dvh] w-full">
                  <HlsVideoPlayer
                    hlsUrl={post.media[0].hls_manifest_url}
                    mp4Url={post.media[0].mp4_fallback_url || post.media[0].public_url}
                    posterUrl={post.media[0].thumbnail_url}
                    autoPlay
                    muted={false}
                  />
                </div>
              ) : (
                <div className="grid gap-2 p-3 w-full max-h-[75dvh] overflow-y-auto">
                  {post.media.map((m) => (
                    /* eslint-disable-next-line @next/next/no-img-element */
                    <img
                      key={m.media_id}
                      src={m.public_url || m.thumbnail_url || ""}
                      alt={m.alt_text || "VYRO"}
                      className="w-full rounded-xl object-contain max-h-[65dvh]"
                    />
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Details: Author, Caption & 2-level Comments */}
          <div
            className={`${hasVisualMedia ? "lg:col-span-5" : "lg:col-span-12"} flex flex-col max-h-[82dvh] p-5`}
          >
            <div className="flex items-center justify-between border-b vyro-border pb-4">
              <Link href={`/u/${post.author.username}`} className="font-semibold hover:underline">
                {post.author.display_name}{" "}
                <span className="text-xs font-normal text-ink-secondary">
                  @{post.author.username}
                </span>
              </Link>
              <div className="flex items-center gap-2">
                {user && !isAuthor && (
                  <button
                    type="button"
                    onClick={() => setReportOpen(true)}
                    aria-label="Báo cáo bài viết"
                    className="rounded-lg p-1.5 text-ink-secondary hover:bg-white/10"
                  >
                    <Flag className="h-4 w-4" />
                  </button>
                )}
                {isAuthor && (
                  <button
                    type="button"
                    onClick={handleDeletePost}
                    aria-label="Xóa bài viết"
                    className="rounded-lg p-1.5 text-red-400 hover:bg-red-500/10"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                )}
              </div>
            </div>

            {post.caption && (
              <p className="mt-3 text-sm text-ink-primary/95 whitespace-pre-wrap border-b vyro-border pb-3">
                {post.caption}
              </p>
            )}

            {productTags.length > 0 && (
              <div className="mt-3 space-y-2 border-b vyro-border pb-3">
                <p className="text-[11px] font-mono text-ink-secondary flex items-center gap-1">
                  <ShoppingBag className="h-3.5 w-3.5 text-brand-pulse" /> Sản phẩm gắn thẻ
                </p>
                {productTags.map((tag) => (
                  <div
                    key={tag.product_id}
                    className="flex items-center justify-between gap-2 rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs"
                  >
                    <div>
                      <p className="font-medium">{tag.product_title}</p>
                      <p className="font-mono text-brand-pulse">
                        {tag.price_amount.toLocaleString("vi-VN")} ₫
                      </p>
                    </div>
                    {user && (
                      <Button size="sm" onClick={() => void handleBuyProduct(tag.product_id)}>
                        Mua qua Ví
                      </Button>
                    )}
                  </div>
                ))}
                {orderNotice && <p className="text-xs text-brand-pulse">{orderNotice}</p>}
              </div>
            )}

            <div className="flex-1 overflow-y-auto py-3 space-y-3">
              {comments.length === 0 ? (
                <p className="text-xs text-ink-secondary">Chưa có bình luận nào.</p>
              ) : (
                comments.map((c) => (
                  <div key={c.id} className="rounded-xl border vyro-border bg-elevated/60 p-3 text-sm">
                    <div className="flex items-center justify-between text-xs text-ink-secondary">
                      <span className="font-semibold text-ink-primary">@{c.author.username}</span>
                      <div className="flex items-center gap-2">
                        {c.is_pinned && <span className="text-brand-pulse">Ghim</span>}
                        {isAuthor && (
                          <button
                            type="button"
                            onClick={() => handlePinComment(c.id)}
                            aria-label="Ghim bình luận"
                            className="hover:text-brand-pulse"
                          >
                            <Pin className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    </div>
                    <p className="mt-1">{c.content}</p>
                    <div className="mt-2 flex items-center gap-4 text-xs text-ink-secondary">
                      <span className="inline-flex items-center gap-1">
                        <Heart className="h-3.5 w-3.5" /> {c.likes_count}
                      </span>
                      {user && (
                        <button
                          type="button"
                          onClick={() => setReplyTo(c)}
                          className="inline-flex items-center gap-1 hover:text-ink-primary"
                        >
                          <Reply className="h-3.5 w-3.5" /> Trả lời
                        </button>
                      )}
                      {c.replies_count > 0 && !repliesByParent[c.id] && (
                        <button
                          type="button"
                          onClick={() => loadReplies(c.id)}
                          className="text-brand-pulse hover:underline"
                        >
                          Xem {c.replies_count} phản hồi
                        </button>
                      )}
                    </div>

                    {repliesByParent[c.id] && (
                      <div className="mt-2.5 pl-3 border-l border-white/10 space-y-2">
                        {repliesByParent[c.id].map((r) => (
                          <div key={r.id} className="text-xs">
                            <span className="font-semibold text-ink-primary">
                              @{r.author.username}
                            </span>{" "}
                            <span className="text-ink-secondary">{r.content}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>

            {user && post.allow_comments && (
              <form onSubmit={handleSubmitComment} className="pt-3 border-t vyro-border space-y-2">
                {replyTo && (
                  <div className="flex items-center justify-between text-xs text-brand-pulse">
                    <span>Đang trả lời @{replyTo.author.username}</span>
                    <button type="button" onClick={() => setReplyTo(null)}>
                      Hủy
                    </button>
                  </div>
                )}
                <div className="flex gap-2">
                  <div className="flex-1">
                    <Input
                      placeholder="Viết bình luận..."
                      value={commentText}
                      onChange={(e) => setCommentText(e.target.value)}
                    />
                  </div>
                  <Button type="submit" aria-label="Gửi">
                    <Send className="h-4 w-4" />
                  </Button>
                </div>
              </form>
            )}
          </div>
        </div>
      </div>

      <Modal open={reportOpen} onClose={() => setReportOpen(false)} title="Báo cáo bài viết">
        <form onSubmit={handleReportSubmit} className="space-y-4">
          <select
            value={reportReason}
            onChange={(e) => setReportReason(e.target.value)}
            className="h-11 w-full rounded-xl border vyro-border bg-surface px-3 text-sm text-ink-primary"
          >
            <option value="SPAM">Spam / Lừa đảo</option>
            <option value="HARASSMENT">Quấy rối</option>
            <option value="NSFW">Nội dung nhạy cảm</option>
            <option value="VIOLENCE">Bạo lực</option>
            <option value="COPYRIGHT">Vi phạm bản quyền</option>
          </select>
          <Input
            label="Mô tả chi tiết"
            value={reportDesc}
            onChange={(e) => setReportDesc(e.target.value)}
            placeholder="Thông tin bổ sung cho kiểm duyệt viên..."
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setReportOpen(false)}>
              Hủy
            </Button>
            <Button type="submit" variant="danger">
              Gửi báo cáo
            </Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}
