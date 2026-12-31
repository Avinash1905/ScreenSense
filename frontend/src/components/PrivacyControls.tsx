import React, { useState } from "react";
import type { PrivacyRule } from "../types";

export interface PrivacyControlsProps {
  privacyPaused: boolean;
  rules: PrivacyRule[];
  onTogglePause: (paused: boolean) => void;
  onAddRule?: (rule: Omit<PrivacyRule, "rule_id">) => void;
  onDeleteRule?: (ruleId: string) => void;
}

export const PrivacyControls: React.FC<PrivacyControlsProps> = ({
  privacyPaused,
  rules,
  onTogglePause,
  onAddRule,
  onDeleteRule,
}) => {
  const [pattern, setPattern] = useState("");
  const [action, setAction] = useState<PrivacyRule["action"]>("redact");
  const [scope, setScope] = useState<PrivacyRule["scope"]>("app");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!pattern.trim() || !onAddRule) return;
    onAddRule({ pattern: pattern.trim(), action, scope, enabled: true });
    setPattern("");
  };

  return (
    <section aria-label="Privacy controls" className="ss-panel">
      <header className="ss-panel-header">
        <h2>Privacy Controls</h2>
        <button
          type="button"
          aria-pressed={privacyPaused}
          onClick={() => onTogglePause(!privacyPaused)}
        >
          {privacyPaused ? "Resume Capture" : "Pause Capture"}
        </button>
      </header>

      <p>
        Status: <strong>{privacyPaused ? "Paused (no capture)" : "Active"}</strong>
      </p>

      {onAddRule && (
        <form onSubmit={handleSubmit} className="ss-rule-form">
          <input
            type="text"
            aria-label="Privacy rule pattern"
            placeholder="e.g. 1Password or .*secret.*"
            value={pattern}
            onChange={(e) => setPattern(e.target.value)}
          />
          <select
            aria-label="Privacy rule scope"
            value={scope}
            onChange={(e) => setScope(e.target.value as PrivacyRule["scope"])}
          >
            <option value="app">App</option>
            <option value="title">Title</option>
            <option value="ocr">OCR</option>
          </select>
          <select
            aria-label="Privacy rule action"
            value={action}
            onChange={(e) => setAction(e.target.value as PrivacyRule["action"])}
          >
            <option value="redact">Redact</option>
            <option value="block">Block</option>
            <option value="allow">Allow</option>
          </select>
          <button type="submit">Add Rule</button>
        </form>
      )}

      {rules.length === 0 ? (
        <p className="ss-empty">No privacy rules configured.</p>
      ) : (
        <ul className="ss-rule-list">
          {rules.map((rule) => (
            <li key={rule.rule_id} className="ss-rule-item">
              <code>{rule.pattern}</code>
              <span>
                {rule.scope} / {rule.action}
              </span>
              {onDeleteRule && (
                <button
                  type="button"
                  aria-label={`Delete rule ${rule.pattern}`}
                  onClick={() => onDeleteRule(rule.rule_id)}
                >
                  Remove
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};
