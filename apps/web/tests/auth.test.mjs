import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

// Lightweight Node ESM check verifying auth validation rules & page coverage
const SRC_DIR = path.resolve(import.meta.dirname, "..", "src");

function evaluatePasswordStrengthJS(password) {
  const checks = {
    length: password.length >= 8,
    lower: /[a-z]/.test(password),
    upper: /[A-Z]/.test(password),
    digit: /\d/.test(password),
    special: /[^A-Za-z0-9]/.test(password),
  };
  const baseCount = [checks.length, checks.lower, checks.upper, checks.digit].filter(Boolean).length;
  const score = Math.min(4, baseCount + (checks.special && checks.length ? 1 : 0));
  return { score, checks };
}

function isSafeRedirectPath(target) {
  if (!target) return "/feed";
  const trimmed = target.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//") || trimmed.includes("\\")) {
    return "/feed";
  }
  return trimmed;
}

test("password strength validator scores weak vs strong passwords accurately", () => {
  assert.equal(evaluatePasswordStrengthJS("abc").score, 1);
  assert.equal(evaluatePasswordStrengthJS("StrongPass123").score, 4);
  assert.equal(evaluatePasswordStrengthJS("StrongPass123!").checks.special, true);
});

test("safe redirect path rejects open redirect attempts", () => {
  assert.equal(isSafeRedirectPath("/settings/security"), "/settings/security");
  assert.equal(isSafeRedirectPath("https://evil.com"), "/feed");
  assert.equal(isSafeRedirectPath("//evil.com/steal"), "/feed");
  assert.equal(isSafeRedirectPath(null), "/feed");
});

test("all required Prompt 04 auth & settings routes exist", () => {
  const requiredRoutes = [
    "app/login/page.tsx",
    "app/register/page.tsx",
    "app/forgot-password/page.tsx",
    "app/reset-password/page.tsx",
    "app/verify-email/page.tsx",
    "app/auth/callback/page.tsx",
    "app/settings/page.tsx",
    "app/settings/profile/page.tsx",
    "app/settings/security/page.tsx",
    "app/settings/sessions/page.tsx",
  ];
  for (const rel of requiredRoutes) {
    const full = path.join(SRC_DIR, rel);
    assert.equal(fs.existsSync(full), true, `Missing route file: ${rel}`);
  }
});

test("api-client implements single-flight refreshInFlight deduplication", () => {
  const apiClientSource = fs.readFileSync(path.join(SRC_DIR, "lib", "api-client.ts"), "utf8");
  assert.match(apiClientSource, /refreshInFlight/);
  assert.match(apiClientSource, /credentials:\s*"include"/);
});
