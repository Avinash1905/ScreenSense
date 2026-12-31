import type {
  CaptureAction,
  CaptureControlResponse,
  DigestResponse,
  FocusSummary,
  HealthResponse,
  PrivacyRule,
  PrivacyRulesResponse,
  RoutineSuggestion,
  SearchMode,
  SearchResponse,
  TimelineResponse,
} from "./types";

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export interface ApiClientOptions {
  baseUrl?: string;
  apiPrefix?: string;
  apiKey?: string;
  fetchImpl?: typeof fetch;
}

export class ScreenSenseApi {
  private readonly baseUrl: string;
  private readonly apiPrefix: string;
  private readonly apiKey?: string;
  private readonly fetchImpl: typeof fetch;

  constructor(options: ApiClientOptions = {}) {
    this.baseUrl = (options.baseUrl ?? "http://127.0.0.1:8765").replace(/\/+$/, "");
    this.apiPrefix = options.apiPrefix ?? "/api/v1";
    this.apiKey = options.apiKey;
    this.fetchImpl = options.fetchImpl ?? globalThis.fetch.bind(globalThis);
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers: Record<string, string> = {
      Accept: "application/json",
      "Content-Type": "application/json",
      ...((init.headers as Record<string, string> | undefined) ?? {}),
    };
    if (this.apiKey) {
      headers["X-API-Key"] = this.apiKey;
    }

    const response = await this.fetchImpl(`${this.baseUrl}${path}`, {
      ...init,
      headers,
    });

    if (!response.ok) {
      const detail = await response.text().catch(() => response.statusText);
      throw new ApiError(`API request failed (${response.status}): ${detail}`, response.status);
    }

    return (await response.json()) as T;
  }

  getHealth(): Promise<HealthResponse> {
    return this.request<HealthResponse>("/health");
  }

  getTimeline(params: { offset?: number; limit?: number; appName?: string } = {}): Promise<TimelineResponse> {
    const qs = new URLSearchParams();
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.appName) qs.set("app_name", params.appName);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<TimelineResponse>(`${this.apiPrefix}/timeline${suffix}`);
  }

  controlCapture(
    action: CaptureAction,
    extra: { app_name?: string; window_title?: string; ocr_text?: string } = {}
  ): Promise<CaptureControlResponse> {
    return this.request<CaptureControlResponse>(`${this.apiPrefix}/capture/control`, {
      method: "POST",
      body: JSON.stringify({ action, ...extra }),
    });
  }

  search(
    query: string,
    options: { mode?: SearchMode; limit?: number; appFilter?: string } = {}
  ): Promise<SearchResponse> {
    return this.request<SearchResponse>(`${this.apiPrefix}/search`, {
      method: "POST",
      body: JSON.stringify({
        query,
        mode: options.mode ?? "hybrid",
        limit: options.limit ?? 20,
        app_filter: options.appFilter ?? null,
      }),
    });
  }

  getFocus(): Promise<FocusSummary> {
    return this.request<FocusSummary>(`${this.apiPrefix}/focus`);
  }

  getDigest(date?: string): Promise<DigestResponse> {
    const suffix = date ? `?date=${encodeURIComponent(date)}` : "";
    return this.request<DigestResponse>(`${this.apiPrefix}/digest${suffix}`);
  }

  async getRoutines(): Promise<RoutineSuggestion[]> {
    const data = await this.request<{ routines: RoutineSuggestion[] }>(`${this.apiPrefix}/routines`);
    return data.routines;
  }

  setRoutineEnabled(routineId: string, enabled: boolean): Promise<RoutineSuggestion> {
    return this.request<RoutineSuggestion>(
      `${this.apiPrefix}/routines/${encodeURIComponent(routineId)}?enabled=${String(enabled)}`,
      { method: "PATCH" }
    );
  }

  getPrivacyRules(): Promise<PrivacyRulesResponse> {
    return this.request<PrivacyRulesResponse>(`${this.apiPrefix}/privacy/rules`);
  }

  savePrivacyRule(rule: PrivacyRule): Promise<PrivacyRule> {
    return this.request<PrivacyRule>(`${this.apiPrefix}/privacy/rules`, {
      method: "POST",
      body: JSON.stringify(rule),
    });
  }

  deletePrivacyRule(ruleId: string): Promise<{ deleted: boolean; rule_id: string }> {
    return this.request<{ deleted: boolean; rule_id: string }>(
      `${this.apiPrefix}/privacy/rules/${encodeURIComponent(ruleId)}`,
      { method: "DELETE" }
    );
  }
}

export const defaultApi = new ScreenSenseApi();
