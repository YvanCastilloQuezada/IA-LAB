const SECRET_ASSIGNMENT = /(["']?(?:api[_-]?key|access[_-]?token|refresh[_-]?token|password|secret)["']?\\s*[:=]\\s*["']?)[^\\s"'\\x60,;}}\\]]+/gi;
const BEARER_TOKEN = /\\b(Bearer\\s+)[A-Za-z0-9._~+\\/-]+=*/gi;
const KNOWN_TOKEN = /\\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,})\\b/g;

/** Redact credentials before text is persisted in the project activity ledger. */
export function redactActivityText(value: string): string {
  return value
    .replace(BEARER_TOKEN, "$1[REDACTED]")
    .replace(SECRET_ASSIGNMENT, "$1[REDACTED]")
    .replace(KNOWN_TOKEN, "[REDACTED_TOKEN]");
}
