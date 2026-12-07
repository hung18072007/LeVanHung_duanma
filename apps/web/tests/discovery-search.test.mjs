import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

import {
  buildSearchUrlParams,
  formatCompactNumber,
  normalizeTagSlug,
  SEARCH_SCOPE_TABS,
  SEARCH_SORT_OPTIONS,
  TRENDING_WINDOW_OPTIONS,
} from "../src/lib/discovery-helpers.ts";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("Prompt 13 discovery-api.ts exposes real Global Search, Hashtag & Explore API functions", () => {
  const apiSrc = fs.readFileSync(path.join(WEB_ROOT, "src/lib/discovery-api.ts"), "utf8");
  for (const sym of [
    "globalSearch",
    "getSearchSuggestions",
    "trackSearchClick",
    "listSearchHistory",
    "deleteSearchHistoryItem",
    "clearSearchHistory",
    "getHashtagDetail",
    "listHashtagPosts",
    "followHashtag",
    "getExploreBundle",
    "getExploreTrending",
    "getExploreRecommended",
    "getMyInterests",
    "updateMyInterests",
    "submitRecommendationFeedback",
  ]) {
    assert.ok(apiSrc.includes(sym), `Missing symbol ${sym} in discovery-api.ts`);
  }
  assert.ok(!apiSrc.includes("mock"), "discovery-api.ts must use real backend endpoints");
});

test("Prompt 13 helper utilities normalize hashtags, compact numbers, and search params", () => {
  assert.equal(normalizeTagSlug("#CongNgheAI"), "congngheai");
  assert.equal(normalizeTagSlug("%23VyroStudio"), "vyrostudio");
  assert.equal(formatCompactNumber(1540), "1.5K");
  assert.equal(formatCompactNumber(2_000_000), "2M");
  assert.equal(formatCompactNumber(42), "42");

  const qs = buildSearchUrlParams({
    q: "cong nghe ai",
    type: "videos",
    sort: "viewed",
    verifiedOnly: true,
    category: "AI",
    days: 7,
  });
  assert.equal(
    qs,
    "q=cong+nghe+ai&type=videos&sort=viewed&verified_only=1&category=AI&days=7"
  );
  assert.ok(SEARCH_SCOPE_TABS.some((t) => t.id === "comments"));
  assert.ok(SEARCH_SORT_OPTIONS.some((o) => o.id === "liked"));
  assert.ok(TRENDING_WINDOW_OPTIONS.some((w) => w.id === "1h"));
});

test("Prompt 13 routes /search, /explore, and /explore/tags/[tag] exist without mock shortcuts", () => {
  const routes = [
    "src/app/search/page.tsx",
    "src/app/explore/page.tsx",
    "src/app/explore/tags/[tag]/page.tsx",
  ];
  for (const rel of routes) {
    const abs = path.join(WEB_ROOT, rel);
    assert.ok(fs.existsSync(abs), `Missing route ${rel}`);
    const content = fs.readFileSync(abs, "utf8");
    assert.ok(!content.includes("mock"), `${rel} must not contain mock data`);
  }

  const appShell = fs.readFileSync(
    path.join(WEB_ROOT, "src/components/shell/AppShell.tsx"),
    "utf8"
  );
  assert.ok(
    appShell.includes("/explore/tags/"),
    "Right panel trending tags must link directly to /explore/tags/[tag]"
  );
});
