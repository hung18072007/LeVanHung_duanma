import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("Prompt 15 analytics-api.ts exports real creator & admin analytics client functions", () => {
  const src = fs.readFileSync(path.join(WEB_ROOT, "src/lib/analytics-api.ts"), "utf8");
  for (const sym of [
    "getCreatorAnalyticsOverview",
    "getCreatorTimeseries",
    "listCreatorAnalyticsContent",
    "getCreatorContentDetail",
    "getCreatorAudienceInsights",
    "createCreatorAnalyticsExport",
    "listCreatorAnalyticsExports",
    "downloadCreatorCsvExport",
    "getAdminPlatformAnalytics",
    "triggerAdminPlatformAggregation",
    "getClientTzOffsetMinutes",
    "formatWatchDuration",
    "formatPctRatio",
  ]) {
    assert.ok(src.includes(sym), `Missing export ${sym} in analytics-api.ts`);
  }
  assert.ok(!src.toLowerCase().includes("mock"), "analytics-api.ts must not contain mocks");
});

test("Prompt 15 analytics-api.ts targets real FastAPI endpoints", () => {
  const src = fs.readFileSync(path.join(WEB_ROOT, "src/lib/analytics-api.ts"), "utf8");
  assert.ok(src.includes("/creator/analytics/overview"));
  assert.ok(src.includes("/creator/analytics/timeseries"));
  assert.ok(src.includes("/creator/analytics/content"));
  assert.ok(src.includes("/creator/analytics/audience"));
  assert.ok(src.includes("/creator/analytics/export"));
  assert.ok(src.includes("/admin/analytics/overview"));
  assert.ok(src.includes("/admin/analytics/aggregate"));
});

test("Prompt 15 creator analytics pages, navigation & admin analytics tab exist and use real APIs", () => {
  const creatorRoutes = [
    "src/app/creator/page.tsx",
    "src/app/creator/dashboard/page.tsx",
    "src/app/creator/analytics/page.tsx",
    "src/app/creator/content/page.tsx",
    "src/app/creator/audience/page.tsx",
  ];
  for (const rel of creatorRoutes) {
    assert.ok(fs.existsSync(path.join(WEB_ROOT, rel)), `Missing route file ${rel}`);
  }

  const components = [
    "src/components/creator/CreatorNav.tsx",
    "src/components/creator/DateRangeBar.tsx",
    "src/components/creator/AnalyticsCharts.tsx",
  ];
  for (const rel of components) {
    assert.ok(fs.existsSync(path.join(WEB_ROOT, rel)), `Missing component file ${rel}`);
  }

  const dashSrc = fs.readFileSync(
    path.join(WEB_ROOT, "src/app/creator/dashboard/page.tsx"),
    "utf8"
  );
  assert.ok(dashSrc.includes("getCreatorAnalyticsOverview"));
  assert.ok(dashSrc.includes("createCreatorAnalyticsExport"));
  assert.ok(dashSrc.includes("downloadCreatorCsvExport"));
  assert.ok(dashSrc.includes("ErrorState"));
  assert.ok(dashSrc.includes("EmptyState"));

  const tsSrc = fs.readFileSync(
    path.join(WEB_ROOT, "src/app/creator/analytics/page.tsx"),
    "utf8"
  );
  assert.ok(tsSrc.includes("getCreatorTimeseries"));
  assert.ok(tsSrc.includes("hourly"));
  assert.ok(tsSrc.includes("daily"));
  assert.ok(tsSrc.includes("weekly"));
  assert.ok(tsSrc.includes("monthly"));

  const contentSrc = fs.readFileSync(
    path.join(WEB_ROOT, "src/app/creator/content/page.tsx"),
    "utf8"
  );
  assert.ok(contentSrc.includes("listCreatorAnalyticsContent"));
  assert.ok(contentSrc.includes("getCreatorContentDetail"));
  assert.ok(contentSrc.includes("retention_milestones"));
  assert.ok(contentSrc.includes("surface_breakdown"));

  const audienceSrc = fs.readFileSync(
    path.join(WEB_ROOT, "src/app/creator/audience/page.tsx"),
    "utf8"
  );
  assert.ok(audienceSrc.includes("getCreatorAudienceInsights"));
  assert.ok(audienceSrc.includes("privacy_notice"));
  assert.ok(audienceSrc.includes("returning_viewers"));
  assert.ok(audienceSrc.includes("hourly_activity"));

  const adminSrc = fs.readFileSync(path.join(WEB_ROOT, "src/app/admin/page.tsx"), "utf8");
  assert.ok(adminSrc.includes("getAdminPlatformAnalytics"));
  assert.ok(adminSrc.includes("triggerAdminPlatformAggregation"));
  assert.ok(adminSrc.includes("Platform Analytics"));
});
