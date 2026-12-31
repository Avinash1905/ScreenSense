import React from "react";
import type { RoutineSuggestion } from "../types";

export interface RoutinesPanelProps {
  routines: RoutineSuggestion[];
  onToggle?: (routineId: string, enabled: boolean) => void;
}

export const RoutinesPanel: React.FC<RoutinesPanelProps> = ({ routines, onToggle }) => (
  <section aria-label="Routine suggestions" className="ss-panel">
    <h2>Routine Suggestions</h2>
    {routines.length === 0 ? (
      <p className="ss-empty">No routines mined yet.</p>
    ) : (
      <ul className="ss-routine-list">
        {routines.map((routine) => (
          <li key={routine.routine_id} className="ss-routine-item">
            <div>
              <strong>{routine.name}</strong>
              <span className="ss-confidence">
                {Math.round(routine.confidence * 100)}% confidence
              </span>
              <ol>
                {routine.steps.map((step, idx) => (
                  <li key={`${routine.routine_id}-${idx}`}>{step}</li>
                ))}
              </ol>
            </div>
            {onToggle && (
              <label>
                <input
                  type="checkbox"
                  checked={routine.enabled}
                  onChange={(e) => onToggle(routine.routine_id, e.target.checked)}
                />
                Enabled
              </label>
            )}
          </li>
        ))}
      </ul>
    )}
  </section>
);
