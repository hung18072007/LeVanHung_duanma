export interface PasswordStrengthResult {
  score: number;
  label: "Rất yếu" | "Yếu" | "Trung bình" | "Mạnh" | "Rất mạnh";
  checks: {
    length: boolean;
    lower: boolean;
    upper: boolean;
    digit: boolean;
    special: boolean;
  };
}

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const USERNAME_RE = /^[a-z0-9_.]{3,30}$/;

export function isValidEmail(email: string): boolean {
  return EMAIL_RE.test(email.trim().toLowerCase());
}

export function isValidUsername(username: string): boolean {
  return USERNAME_RE.test(username.trim().toLowerCase());
}

export function evaluatePasswordStrength(password: string): PasswordStrengthResult {
  const checks = {
    length: password.length >= 8,
    lower: /[a-z]/.test(password),
    upper: /[A-Z]/.test(password),
    digit: /\d/.test(password),
    special: /[^A-Za-z0-9]/.test(password),
  };

  const baseCount = [checks.length, checks.lower, checks.upper, checks.digit].filter(Boolean).length;
  const score = Math.min(4, baseCount + (checks.special && checks.length ? 1 : 0));
  const labels: PasswordStrengthResult["label"][] = [
    "Rất yếu",
    "Yếu",
    "Trung bình",
    "Mạnh",
    "Rất mạnh",
  ];
  return {
    score,
    label: labels[score] ?? "Rất yếu",
    checks,
  };
}

export function passwordsMatch(password: string, confirmPassword: string): boolean {
  return password.length > 0 && password === confirmPassword;
}

export function isSafeRedirectPath(target: string | null | undefined): string {
  if (!target) return "/feed";
  const trimmed = target.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//") || trimmed.includes("\\")) {
    return "/feed";
  }
  return trimmed;
}
