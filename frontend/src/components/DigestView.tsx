import React from "react";
import type { DigestResponse } from "../types";

export interface DigestViewProps {
  digest: DigestResponse | null;
}

export const DigestView: React.FC<DigestViewProps> = ({ digest }) => (
  <section aria-label="Daily digest" className="ss-panel">
    <h2>Daily Digest</h2>
    {!digest ? (
      <p className="ss-empty">No digest generated yet.</p>
    ) : (
      <article className="ss-digest-card">
        <header>
          <strong>{digest.date}</strong>
          <span>{digest.frame_count} frames</span>
          <span>Focus {digest.focus_score.toFixed(1)}</span>
        </header>
        <p>{digest.summary}</p>
        {digest.highlights.length > 0 && (
          <ul>
            {digest.highlights.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        )}
      </article>
    )}
  </section>
);
