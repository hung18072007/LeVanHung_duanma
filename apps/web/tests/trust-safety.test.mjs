import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("Prompt 12 Trust & Safety API client and category constants exist cleanly", () => {
  const apiSrc = fs.readFileSync(path.join(WEB_ROOT, "src/lib/trust-safety-api.ts"), "utf8");
  for (const sym of [
    "REPORT_CATEGORIES",
    "ENFORCEMENT_LABELS",
    "blockUser",
    "unblockUser",
    "muteUser",
    "unmuteUser",
    "restrictUser",
    "unrestrictUser",
    "submitSafetyReport",
    "getAccountSafetyStatus",
    "submitAppeal",
    "listCommunityPolicies",
    "submitCopyrightComplaint",
  ]) {
    assert.ok(apiSrc.includes(sym), `Missing symbol ${sym} in trust-safety-api.ts`);
  }
  assert.ok(!apiSrc.includes("mock"), "trust-safety-api.ts must not rely on mock stubs");
});

test("Prompt 12 routes and reusable safety modals integrate real endpoints", () => {
  const requiredFiles = [
    "src/components/safety/ReportModal.tsx",
    "src/components/safety/UserSafetyControls.tsx",
    "src/app/settings/safety/page.tsx",
    "src/app/safety/account-status/page.tsx",
    "src/app/guidelines/page.tsx",
    "src/app/admin/moderation/page.tsx",
  ];
  for (const rel of requiredFiles) {
    assert.ok(fs.existsSync(path.join(WEB_ROOT, rel)), `Missing route/component ${rel}`);
  }

  const profileView = fs.readFileSync(
    path.join(WEB_ROOT, "src/components/profile/ProfileView.tsx"),
    "utf8"
  );
  assert.ok(profileView.includes("BlockConfirmModal"));
  assert.ok(profileView.includes("MuteSettingsModal"));
  assert.ok(profileView.includes("RestrictSettingsModal"));
  assert.ok(profileView.includes("ReportModal"));

  const postCard = fs.readFileSync(
    path.join(WEB_ROOT, "src/components/feed/PostCard.tsx"),
    "utf8"
  );
  assert.ok(postCard.includes("ReportModal"));
  assert.ok(postCard.includes('targetType="POST"'));

  const settingsNav = fs.readFileSync(
    path.join(WEB_ROOT, "src/components/settings/SettingsNav.tsx"),
    "utf8"
  );
  assert.ok(settingsNav.includes("/settings/safety"));
});
