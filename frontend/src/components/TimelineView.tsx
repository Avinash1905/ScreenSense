import React, { useMemo, useState } from "react";
import type { FrameRecord } from "../types";

export interface TimelineViewProps {
  frames: FrameRecord[];
  onDeleteFrame?: (frameId: string) => void;
}

export const TimelineView: React.FC<TimelineViewProps> = ({ frames, onDeleteFrame }) => {
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [appFilter, setAppFilter] = useState("");

  const filtered = useMemo(() => {
    const query = appFilter.trim().toLowerCase();
    if (!query) return frames;
    return frames.filter(
      (f) =>
        f.app_name.toLowerCase().includes(query) ||
        f.window_title.toLowerCase().includes(query)
    );
  }, [frames, appFilter]);

  const clampedIndex = Math.min(selectedIndex, Math.max(0, filtered.length - 1));
  const activeFrame = filtered[clampedIndex];

  return (
    <section aria-label="Timeline scrubber" className="ss-panel">
      <header className="ss-panel-header">
        <h2>Timeline</h2>
        <input
          type="search"
          aria-label="Filter timeline by app or title"
          placeholder="Filter by app or window title..."
          value={appFilter}
          onChange={(e) => {
            setAppFilter(e.target.value);
            setSelectedIndex(0);
          }}
        />
      </header>

      {filtered.length === 0 ? (
        <p className="ss-empty">No captured frames match the current filter.</p>
      ) : (
        <>
          <label className="ss-scrubber">
            <span>
              Frame {clampedIndex + 1} of {filtered.length}
            </span>
            <input
              type="range"
              aria-label="Scrub timeline frames"
              min={0}
              max={filtered.length - 1}
              value={clampedIndex}
              onChange={(e) => setSelectedIndex(Number(e.target.value))}
            />
          </label>

          {activeFrame && (
            <article className="ss-frame-card" data-testid="active-frame">
              <div className="ss-frame-meta">
                <strong>{activeFrame.app_name}</strong>
                <span>{activeFrame.window_title || "Untitled window"}</span>
                <time dateTime={new Date(activeFrame.timestamp * 1000).toISOString()}>
                  {new Date(activeFrame.timestamp * 1000).toLocaleTimeString()}
                </time>
                {activeFrame.redacted && <span className="ss-badge">Redacted</span>}
              </div>
              <pre className="ss-ocr-preview">
                {activeFrame.ocr_text || "No OCR text extracted."}
              </pre>
              {onDeleteFrame && (
                <button
                  type="button"
                  onClick={() => onDeleteFrame(activeFrame.frame_id)}
                >
                  Delete frame
                </button>
              )}
            </article>
          )}
        </>
      )}
    </section>
  );
};
