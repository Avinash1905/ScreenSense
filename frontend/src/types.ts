export interface HealthResponse {
  status: string;
  version: string;
  uptime_seconds: number;
  capture_running: boolean;
  privacy_paused: boolean;
  frame_count: number;
}

export interface FrameRecord {
  frame_id: string;
  timestamp: number;
  app_name: string;
  window_title: string;
  ocr_text: string;
  diff_score: number;
  redacted: boolean;
  tags: string[];
}

export interface TimelineResponse {
  frames: FrameRecord[];
  total: number;
  offset: number;
  limit: number;
}

export type CaptureAction = "start" | "stop" | "pause" | "resume" | "snapshot";

export interface CaptureControlResponse {
  capture_running: boolean;
  privacy_paused: boolean;
  action: CaptureAction;
  frame_id?: string | null;
}

export type SearchMode = "bm25" | "vector" | "hybrid";

export interface SearchHit {
  frame_id: string;
  score: number;
  app_name: string;
  window_title: string;
  snippet: string;
  timestamp: number;
}

export interface SearchResponse {
  query: string;
  mode: SearchMode;
  hits: SearchHit[];
  total: number;
}

export interface FocusSummary {
  focus_score: number;
  total_active_seconds: number;
  context_switches: number;
  deep_work_minutes: number;
  top_apps: Record<string, number>;
}

export interface DigestResponse {
  date: string;
  summary: string;
  highlights: string[];
  focus_score: number;
  frame_count: number;
}

export interface RoutineSuggestion {
  routine_id: string;
  name: string;
  confidence: number;
  steps: string[];
  enabled: boolean;
}

export interface PrivacyRule {
  rule_id: string;
  pattern: string;
  action: "redact" | "block" | "allow";
  scope: "app" | "title" | "ocr";
  enabled: boolean;
}

export interface PrivacyRulesResponse {
  rules: PrivacyRule[];
  total: number;
  privacy_paused: boolean;
}

export interface AuditEntry {
  entry_id: string;
  timestamp: number;
  actor: string;
  action: string;
  resource: string;
  prev_hash: string;
  entry_hash: string;
}
