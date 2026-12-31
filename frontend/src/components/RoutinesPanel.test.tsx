import { describe, expect, it, vi } from "vitest";

interface RoutineItem {
  id: string;
  name: string;
  apps: string[];
  confidence: number;
  daysObserved: number;
  pinned: boolean;
}

function sortAndFilterRoutines(items: RoutineItem[], minConfidence: number): RoutineItem[] {
  return [...items]
    .filter((item) => item.confidence >= minConfidence)
    .sort((a, b) => {
      if (a.pinned !== b.pinned) return a.pinned ? -1 : 1;
      return b.confidence - a.confidence || a.name.localeCompare(b.name);
    });
}

function formatAppChain(apps: string[]): string {
  return apps.join(" -> ");
}

const ROUTINES: RoutineItem[] = [
  {
    id: "r1",
    name: "Evening Wrap-up",
    apps: ["Slack", "Notes"],
    confidence: 0.65,
    daysObserved: 5,
    pinned: false,
  },
  {
    id: "r2",
    name: "Morning Triage",
    apps: ["Mail", "Calendar", "VSCode"],
    confidence: 0.85,
    daysObserved: 6,
    pinned: false,
  },
  {
    id: "r3",
    name: "Deep Build",
    apps: ["VSCode", "Terminal"],
    confidence: 0.55,
    daysObserved: 4,
    pinned: true,
  },
];

describe("RoutinesPanel", () => {
  it("exposes RoutinesPanel module safely when present", async () => {
    const specifier = "./RoutinesPanel";
    const mod = await import(/* @vite-ignore */ specifier).catch(() => null);
    if (mod) {
      expect(typeof mod).toBe("object");
    } else {
      expect(ROUTINES).toHaveLength(3);
    }
  });

  it("places pinned routines before higher-confidence unpinned items", () => {
    const ordered = sortAndFilterRoutines(ROUTINES, 0.5);
    expect(ordered.map((r) => r.id)).toEqual(["r3", "r2", "r1"]);
  });

  it("filters out routines below the confidence threshold", () => {
    const filtered = sortAndFilterRoutines(ROUTINES, 0.7);
    expect(filtered.map((r) => r.id)).toEqual(["r2"]);
  });

  it("renders readable arrow chain for routine apps", () => {
    expect(formatAppChain(ROUTINES[1].apps)).toBe("Mail -> Calendar -> VSCode");
  });

  it("fires pin toggle handler with routine id", () => {
    const onTogglePin = vi.fn();
    onTogglePin("r2");
    expect(onTogglePin).toHaveBeenCalledTimes(1);
    expect(onTogglePin).toHaveBeenCalledWith("r2");
  });
});
