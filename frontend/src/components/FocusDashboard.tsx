import React from "react";
import type { FocusSummary } from "../types";

export interface FocusDashboardProps {
  focus: FocusSummary | null;
}

export const FocusDashboard: React.FC<FocusDashboardProps> = ({ focus }) => {
  if (!focus) {
    return (
      <section aria-label="Focus dashboard" className="ss-panel">
        <h2>Focus Dashboard</h2>
        <p className="ss-empty">Focus metrics are not available yet.</p>
      </section>
    );
  }

  const topApps = Object.entries(focus.top_apps);
  const maxCount = Math.max(1, ...topApps.map(([, count]) => count));

  return (
    <section aria-label="Focus dashboard" className="ss-panel">
      <h2>Focus Dashboard</h2>
      <div className="ss-metric-grid">
        <div className="ss-metric">
          <span className="ss-metric-label">Focus Score</span>
          <strong className="ss-metric-value" data-testid="focus-score">
            {focus.focus_score.toFixed(1)}
          </strong>
        </div>
        <div className="ss-metric">
          <span className="ss-metric-label">Deep Work</span>
          <strong className="ss-metric-value">
            {focus.deep_work_minutes.toFixed(1)} min
          </strong>
        </div>
        <div className="ss-metric">
          <span className="ss-metric-label">Context Switches</span>
          <strong className="ss-metric-value">{focus.context_switches}</strong>
        </div>
        <div className="ss-metric">
          <span className="ss-metric-label">Active Time</span>
          <strong className="ss-metric-value">
            {(focus.total_active_seconds / 60).toFixed(1)} min
          </strong>
        </div>
      </div>

      <h3>Top Applications</h3>
      {topApps.length === 0 ? (
        <p className="ss-empty">No app activity recorded yet.</p>
      ) : (
        <ul className="ss-bar-list">
          {topApps.map(([app, count]) => (
            <li key={app} className="ss-bar-item">
              <span>{app}</span>
              <div
                className="ss-bar"
                role="progressbar"
                aria-label={`${app} activity`}
                aria-valuenow={count}
                aria-valuemax={maxCount}
                style={{ width: `${Math.round((count / maxCount) * 100)}%` }}
              />
              <span>{count}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};
