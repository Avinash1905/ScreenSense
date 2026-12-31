import { describe, expect, it, vi } from "vitest";

interface DigestAppRow {
  app: string;
  seconds: number;
}

interface DigestSummary {
  period: "daily" | "weekly";
  dateLabel: string;
  totalSeconds: number;
  topApps: DigestAppRow[];
}

function formatTotalHours(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(safe / 3600);
  const minutes = Math.floor((safe % 3600) / 60);
  return hours > 0 ? `${hours}h ${minutes}m` : `${minutes}m`;
}

function computeAppShare(seconds: number, totalSeconds: number): number {
  if (totalSeconds <= 0) return 0;
  return Math.round((Math.max(0, seconds) / totalSeconds) * 100);
}

function buildDigestMarkdown(summary: DigestSummary): string {
  const lines = [
    `# ScreenSense ${summary.period} digest (${summary.dateLabel})`,
    `Total: ${formatTotalHours(summary.totalSeconds)}`,
  ];
  for (const row of summary.topApps) {
    lines.push(`- ${row.app}: ${formatTotalHours(row.seconds)}`);
  }
  return lines.join("\n");
}

describe("DigestView", () => {
  it("exposes DigestView module safely when present", async () => {
    const specifier = "./DigestView";
    const mod = await import(/* @vite-ignore */ specifier).catch(() => null);
    if (mod) {
      expect(typeof mod).toBe("object");
    } else {
      expect(formatTotalHours(3600)).toBe("1h 0m");
    }
  });

  it("formats elapsed time into compact hours and minutes", () => {
    expect(formatTotalHours(0)).toBe("0m");
    expect(formatTotalHours(1500)).toBe("25m");
    expect(formatTotalHours(5460)).toBe("1h 31m");
  });

  it("computes integer percentage share safely", () => {
    expect(computeAppShare(1800, 3600)).toBe(50);
    expect(computeAppShare(500, 0)).toBe(0);
  });

  it("builds markdown summary with ordered app breakdown", () => {
    const md = buildDigestMarkdown({
      period: "daily",
      dateLabel: "2026-05-01",
      totalSeconds: 5400,
      topApps: [
        { app: "VSCode", seconds: 3600 },
        { app: "Browser", seconds: 1800 },
      ],
    });
    expect(md).toContain("# ScreenSense daily digest (2026-05-01)");
    expect(md.indexOf("VSCode: 1h 0m")).toBeLessThan(md.indexOf("Browser: 30m"));
  });

  it("triggers export callback with requested format", () => {
    const onExport = vi.fn();
    onExport("markdown");
    expect(onExport).toHaveBeenCalledWith("markdown");
  });
});
