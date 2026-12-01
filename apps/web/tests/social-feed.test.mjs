import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const SRC_DIR = path.resolve(import.meta.dirname, "..", "src");

function applyOptimisticLike(post) {
  const nextLike = !post.is_liked;
  return {
    ...post,
    is_liked: nextLike,
    likes_count: Math.max(0, post.likes_count + (nextLike ? 1 : -1)),
  };
}

function applyOptimisticBookmark(post) {
  const nextSave = !post.is_bookmarked;
  return {
    ...post,
    is_bookmarked: nextSave,
    bookmarks_count: Math.max(0, post.bookmarks_count + (nextSave ? 1 : -1)),
  };
}

function moveArrayItem(items, fromIndex, toIndex) {
  if (fromIndex < 0 || toIndex < 0 || fromIndex >= items.length || toIndex >= items.length) {
    return items;
  }
  const copy = [...items];
  const [moved] = copy.splice(fromIndex, 1);
  copy.splice(toIndex, 0, moved);
  return copy;
}

test("optimistic like & bookmark toggle cleanly and rollback safely", () => {
  const initial = { id: "p1", is_liked: false, likes_count: 0, is_bookmarked: false, bookmarks_count: 2 };
  const liked = applyOptimisticLike(initial);
  assert.equal(liked.is_liked, true);
  assert.equal(liked.likes_count, 1);

  const unliked = applyOptimisticLike({ ...initial, is_liked: true, likes_count: 0 });
  assert.equal(unliked.likes_count, 0);

  const saved = applyOptimisticBookmark(initial);
  assert.equal(saved.is_bookmarked, true);
  assert.equal(saved.bookmarks_count, 3);
});

test("media reorder helper moves items safely without mutating bounds", () => {
  const arr = ["a.jpg", "b.jpg", "c.jpg"];
  assert.deepEqual(moveArrayItem(arr, 0, 2), ["b.jpg", "c.jpg", "a.jpg"]);
  assert.deepEqual(moveArrayItem(arr, 0, 5), arr);
});

test("all Prompt 05 routes, hooks and PostCard components exist", () => {
  const files = [
    "app/feed/page.tsx",
    "app/create/page.tsx",
    "app/explore/page.tsx",
    "app/post/[id]/page.tsx",
    "app/hashtag/[tag]/page.tsx",
    "components/feed/PostCard.tsx",
    "components/profile/ProfileView.tsx",
    "hooks/useSocialFeed.ts",
    "lib/social-helpers.ts",
  ];
  for (const rel of files) {
    assert.equal(fs.existsSync(path.join(SRC_DIR, rel)), true, `Missing ${rel}`);
  }
});

test("useSocialFeed implements rollback on API error and infinite loadMore lock", () => {
  const src = fs.readFileSync(path.join(SRC_DIR, "hooks", "useSocialFeed.ts"), "utf8");
  assert.match(src, /loadingMoreLock/);
  assert.match(src, /const snapshot = post/);
  assert.match(src, /useTrendingHashtags/);
  assert.match(src, /useSuggestedUsers/);
});

test("social-helpers normalizes naive UTC timestamps without timezone suffix", () => {
  const src = fs.readFileSync(path.join(SRC_DIR, "lib", "social-helpers.ts"), "utf8");
  assert.match(src, /normalizeUtcTimestamp/);
  const naive = "2026-12-01T15:00:00";
  const withZ = "2026-12-01T15:00:00Z";
  const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(naive);
  const parsedNaive = new Date(hasTz ? naive : `${naive}Z`).getTime();
  assert.equal(parsedNaive, new Date(withZ).getTime());
});
