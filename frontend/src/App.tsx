import React, { useEffect, useState } from "react";
import { ScreenSenseApi, defaultApi } from "./api";
import { DigestView } from "./components/DigestView";
import { FocusDashboard } from "./components/FocusDashboard";
import { PrivacyControls } from "./components/PrivacyControls";
import { RoutinesPanel } from "./components/RoutinesPanel";
import { SearchPanel } from "./components/SearchPanel";
import { TimelineView } from "./components/TimelineView";
import type {
  DigestResponse,
  FocusSummary,
  FrameRecord,
  PrivacyRule,
  RoutineSuggestion,
  SearchHit,
  SearchMode,
} from "./types";

type TabId = "timeline" | "search" | "focus" | "digest" | "routines" | "privacy";

export interface AppProps {
  api?: ScreenSenseApi;
}

const TABS: Array<{ id: TabId; label: string }> = [
  { id: "timeline", label: "Timeline" },
  { id: "search", label: "Search" },
  { id: "focus", label: "Focus" },
  { id: "digest", label: "Digest" },
  { id: "routines", label: "Routines" },
  { id: "privacy", label: "Privacy" },
];

export const App: React.FC<AppProps> = ({ api = defaultApi }) => {
  const [activeTab, setActiveTab] = useState<TabId>("timeline");
  const [frames, setFrames] = useState<FrameRecord[]>([]);
  const [focus, setFocus] = useState<FocusSummary | null>(null);
  const [digest, setDigest] = useState<DigestResponse | null>(null);
  const [routines, setRoutines] = useState<RoutineSuggestion[]>([]);
  const [rules, setRules] = useState<PrivacyRule[]>([]);
  const [privacyPaused, setPrivacyPaused] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const [tl, fx, dg, rt, pr] = await Promise.all([
          api.getTimeline({ limit: 50 }),
          api.getFocus(),
          api.getDigest(),
          api.getRoutines(),
          api.getPrivacyRules(),
        ]);
        if (cancelled) return;
        setFrames(tl.frames);
        setFocus(fx);
        setDigest(dg);
        setRoutines(rt);
        setRules(pr.rules);
        setPrivacyPaused(pr.privacy_paused);
        setError(null);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load ScreenSense state");
        }
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [api]);

  const handleSearch = async (query: string, mode: SearchMode): Promise<SearchHit[]> => {
    const res = await api.search(query, { mode });
    return res.hits;
  };

  const handleTogglePause = async (paused: boolean) => {
    const res = await api.controlCapture(paused ? "pause" : "resume");
    setPrivacyPaused(res.privacy_paused);
  };

  const handleToggleRoutine = async (routineId: string, enabled: boolean) => {
    const updated = await api.setRoutineEnabled(routineId, enabled);
    setRoutines((prev) =>
      prev.map((item) => (item.routine_id === routineId ? updated : item))
    );
  };

  const handleAddRule = async (rule: Omit<PrivacyRule, "rule_id">) => {
    const saved = await api.savePrivacyRule({
      rule_id: `rule-${Date.now()}`,
      ...rule,
    });
    setRules((prev) => [...prev, saved]);
  };

  const handleDeleteRule = async (ruleId: string) => {
    await api.deletePrivacyRule(ruleId);
    setRules((prev) => prev.filter((item) => item.rule_id !== ruleId));
  };

  return (
    <div className="ss-app">
      <header className="ss-header">
        <h1>ScreenSense</h1>
        <span className="ss-status">
          {privacyPaused ? "Capture Paused" : "Capture Ready"}
        </span>
      </header>

      <nav aria-label="Primary navigation" className="ss-tabs">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            aria-current={activeTab === tab.id ? "page" : undefined}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {error && (
        <p role="alert" className="ss-error">
          {error}
        </p>
      )}

      <main className="ss-main">
        {activeTab === "timeline" && <TimelineView frames={frames} />}
        {activeTab === "search" && <SearchPanel onSearch={handleSearch} />}
        {activeTab === "focus" && <FocusDashboard focus={focus} />}
        {activeTab === "digest" && <DigestView digest={digest} />}
        {activeTab === "routines" && (
          <RoutinesPanel routines={routines} onToggle={handleToggleRoutine} />
        )}
        {activeTab === "privacy" && (
          <PrivacyControls
            privacyPaused={privacyPaused}
            rules={rules}
            onTogglePause={handleTogglePause}
            onAddRule={handleAddRule}
            onDeleteRule={handleDeleteRule}
          />
        )}
      </main>
    </div>
  );
};

export default App;
