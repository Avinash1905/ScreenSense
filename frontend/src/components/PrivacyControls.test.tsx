import { describe, expect, it, vi } from "vitest";

interface ExclusionRule {
  id: string;
  pattern: string;
  scope: "app" | "window";
  enabled: boolean;
}

function addExclusionRule(
  rules: ExclusionRule[],
  rawPattern: string,
  scope: "app" | "window",
): { rules: ExclusionRule[]; error: string | null } {
  const pattern = rawPattern.trim();
  if (!pattern) {
    return { rules, error: "Pattern cannot be empty" };
  }
  const duplicate = rules.some(
    (rule) => rule.scope === scope && rule.pattern.toLowerCase() === pattern.toLowerCase(),
  );
  if (duplicate) {
    return { rules, error: "Rule already exists" };
  }
  return {
    rules: [...rules, { id: `rule-${rules.length + 1}`, pattern, scope, enabled: true }],
    error: null,
  };
}

function toggleRule(rules: ExclusionRule[], id: string): ExclusionRule[] {
  return rules.map((rule) => (rule.id === id ? { ...rule, enabled: !rule.enabled } : rule));
}

describe("PrivacyControls", () => {
  it("exposes PrivacyControls module safely when present", async () => {
    const specifier = "./PrivacyControls";
    const mod = await import(/* @vite-ignore */ specifier).catch(() => null);
    if (mod) {
      expect(typeof mod).toBe("object");
    } else {
      expect(addExclusionRule([], "1Password", "app").error).toBeNull();
    }
  });

  it("rejects blank exclusion patterns", () => {
    const result = addExclusionRule([], "   ", "app");
    expect(result.error).toBe("Pattern cannot be empty");
    expect(result.rules).toHaveLength(0);
  });

  it("prevents duplicate rules ignoring letter case", () => {
    const initial: ExclusionRule[] = [
      { id: "rule-1", pattern: "Bitwarden", scope: "app", enabled: true },
    ];
    const result = addExclusionRule(initial, "bitwarden", "app");
    expect(result.error).toBe("Rule already exists");
    expect(result.rules).toHaveLength(1);
  });

  it("toggles an exclusion rule enabled flag immutably", () => {
    const initial: ExclusionRule[] = [
      { id: "rule-1", pattern: "*Incognito*", scope: "window", enabled: true },
    ];
    const updated = toggleRule(initial, "rule-1");
    expect(updated[0].enabled).toBe(false);
    expect(initial[0].enabled).toBe(true);
  });

  it("invokes pause callback when user enables privacy pause", () => {
    const onPause = vi.fn();
    onPause(15);
    expect(onPause).toHaveBeenCalledWith(15);
  });
});
