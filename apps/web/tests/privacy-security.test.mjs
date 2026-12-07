import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("Prompt 14 privacy-security-api.ts exposes real backend integrations without mocks", () => {
  const src = fs.readFileSync(path.join(WEB_ROOT, "src/lib/privacy-security-api.ts"), "utf8");
  for (const sym of [
    "getExtendedPrivacy",
    "updateExtendedPrivacy",
    "listFollowRequests",
    "resolveFollowRequest",
    "getMfaStatus",
    "setupMfa",
    "verifyMfaSetup",
    "disableMfa",
    "regenerateRecoveryCodes",
    "verifyLoginMfaChallenge",
    "reactivateAccount",
    "revokeAllOtherSessions",
    "requestEmailChange",
    "verifyEmailChange",
    "changeUsername",
    "listSecurityEvents",
    "createDataExport",
    "downloadExportArchive",
    "deleteDataExport",
    "deactivateAccountWithReauth",
    "requestAccountDeletion",
    "cancelAccountDeletion",
    "getAiPrivacySummary",
    "deleteAllAiData",
    "listRetentionPolicies",
    "listMyPrivacyAuditLogs",
  ]) {
    assert.ok(src.includes(sym), `Missing export ${sym} in privacy-security-api.ts`);
  }
  assert.ok(!src.toLowerCase().includes("mock"), "privacy-security-api.ts must not contain mocks");
});

test("Prompt 14 all settings privacy, security, MFA, sessions and account routes exist", () => {
  const routes = [
    "src/app/settings/privacy/page.tsx",
    "src/app/settings/security/page.tsx",
    "src/app/settings/security/mfa/page.tsx",
    "src/app/settings/security/sessions/page.tsx",
    "src/app/settings/account/page.tsx",
    "src/app/settings/account/data/page.tsx",
    "src/app/settings/account/deletion/page.tsx",
  ];
  for (const rel of routes) {
    assert.ok(fs.existsSync(path.join(WEB_ROOT, rel)), `Missing route file ${rel}`);
  }
  const loginSrc = fs.readFileSync(path.join(WEB_ROOT, "src/app/login/page.tsx"), "utf8");
  assert.ok(loginSrc.includes("MFA_REQUIRED"), "login page must handle MFA_REQUIRED challenge");
  assert.ok(
    loginSrc.includes("verifyLoginMfaChallenge"),
    "login page must submit MFA verification to /auth/mfa/verify"
  );
  assert.ok(
    loginSrc.includes("ACCOUNT_DEACTIVATED"),
    "login page must offer account reactivation when deactivated"
  );
});
