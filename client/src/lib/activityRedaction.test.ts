import { describe, expect, it } from "vitest";
import { redactActivityText } from "./activityRedaction";

describe("redactActivityText", () => {
  it("redacts bearer credentials", () => {
    expect(redactActivityText("Authorization: Bearer abc.def-123"))
      .toBe("Authorization: Bearer [REDACTED]");
  });

  it("redacts plain and JSON-style secret assignments", () => {
    const value = 'api_key=alpha password: beta {"access_token": "gamma"}';
    const result = redactActivityText(value);
    expect(result).not.toContain("alpha");
    expect(result).not.toContain("beta");
    expect(result).not.toContain("gamma");
    expect(result).toContain("[REDACTED]");
  });

  it("redacts recognized provider token formats", () => {
    const value = "ghp_123456789012345678901234 sk-123456789012345678901234";
    const result = redactActivityText(value);
    expect(result).not.toContain("ghp_");
    expect(result).not.toContain("sk-");
    expect(result.match(/\\[REDACTED_TOKEN\\]/g)).toHaveLength(2);
  });

  it("preserves ordinary text", () => {
    expect(redactActivityText("La prueba IA LAB OK terminó."))
      .toBe("La prueba IA LAB OK terminó.");
  });
});
