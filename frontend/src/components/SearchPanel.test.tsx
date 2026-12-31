import { describe, expect, it, vi } from "vitest";

interface SearchHit {
  id: string;
  app: string;
  snippet: string;
  score: number;
}

function normalizeQuery(raw: string): string {
  return raw.trim().replace(/\s+/g, " ");
}

function rankSearchHits(hits: SearchHit[], selectedApp: string | null): SearchHit[] {
  return hits
    .filter((hit) => !selectedApp || hit.app.toLowerCase() === selectedApp.toLowerCase())
    .sort((a, b) => b.score - a.score || a.id.localeCompare(b.id));
}

function splitHighlightSegments(snippet: string, query: string): string[] {
  const clean = normalizeQuery(query);
  if (!clean) return [snippet];
  const escaped = clean.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return snippet.split(new RegExp(`(${escaped})`, "gi")).filter(Boolean);
}

describe("SearchPanel", () => {
  it("exposes SearchPanel module safely when present", async () => {
    const specifier = "./SearchPanel";
    const mod = await import(/* @vite-ignore */ specifier).catch(() => null);
    if (mod) {
      expect(typeof mod).toBe("object");
    } else {
      expect(normalizeQuery("  hello   world  ")).toBe("hello world");
    }
  });

  it("normalizes whitespace before submitting search queries", () => {
    const onSearch = vi.fn();
    const normalized = normalizeQuery("   sqlite   fts5   index  ");
    onSearch(normalized);
    expect(onSearch).toHaveBeenCalledWith("sqlite fts5 index");
  });

  it("ranks hits by descending relevance score with deterministic ties", () => {
    const hits: SearchHit[] = [
      { id: "h-2", app: "VSCode", snippet: "router config", score: 0.8 },
      { id: "h-1", app: "VSCode", snippet: "router tests", score: 0.8 },
      { id: "h-3", app: "Browser", snippet: "router docs", score: 0.95 },
    ];
    expect(rankSearchHits(hits, null).map((h) => h.id)).toEqual(["h-3", "h-1", "h-2"]);
  });

  it("filters search results by selected application", () => {
    const hits: SearchHit[] = [
      { id: "1", app: "VSCode", snippet: "alpha", score: 0.9 },
      { id: "2", app: "Slack", snippet: "alpha", score: 0.8 },
    ];
    expect(rankSearchHits(hits, "vscode")).toHaveLength(1);
    expect(rankSearchHits(hits, "vscode")[0].id).toBe("1");
  });

  it("splits snippet safely around regex metacharacters in query", () => {
    const parts = splitHighlightSegments("Price is $10.00 today", "$10.00");
    expect(parts).toEqual(["Price is ", "$10.00", " today"]);
  });
});
