import React, { useState } from "react";
import type { SearchHit, SearchMode } from "../types";

export interface SearchPanelProps {
  onSearch: (query: string, mode: SearchMode) => Promise<SearchHit[]>;
}

export const SearchPanel: React.FC<SearchPanelProps> = ({ onSearch }) => {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<SearchMode>("hybrid");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const results = await onSearch(query.trim(), mode);
      setHits(results);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section aria-label="OCR search console" className="ss-panel">
      <h2>Search Screen Memory</h2>
      <form onSubmit={handleSubmit} className="ss-search-form">
        <input
          type="text"
          aria-label="OCR search query"
          placeholder="Search captured text, apps, or window titles..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <select
          aria-label="Search mode"
          value={mode}
          onChange={(e) => setMode(e.target.value as SearchMode)}
        >
          <option value="hybrid">Hybrid</option>
          <option value="bm25">BM25</option>
          <option value="vector">Vector</option>
        </select>
        <button type="submit" disabled={loading}>
          {loading ? "Searching..." : "Search"}
        </button>
      </form>

      {error && (
        <p role="alert" className="ss-error">
          {error}
        </p>
      )}

      {hits.length === 0 ? (
        <p className="ss-empty">No search results yet.</p>
      ) : (
        <ul className="ss-hit-list" data-testid="search-results">
          {hits.map((hit) => (
            <li key={hit.frame_id} className="ss-hit-item">
              <div className="ss-hit-header">
                <strong>{hit.app_name}</strong>
                <span>{hit.window_title}</span>
                <span className="ss-score">{hit.score.toFixed(2)}</span>
              </div>
              <p>{hit.snippet}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};
