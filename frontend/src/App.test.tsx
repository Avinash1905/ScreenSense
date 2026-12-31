import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";
import type { ScreenSenseApi } from "./api";

function createMockApi(): ScreenSenseApi {
  return {
    getHealth: vi.fn().mockResolvedValue({
      status: "ok",
      version: "0.1.0",
      uptime_seconds: 12,
      capture_running: true,
      privacy_paused: false,
      frame_count: 1,
    }),
    getTimeline: vi.fn().mockResolvedValue({
      frames: [
        {
          frame_id: "f-1",
          timestamp: 1700000000,
          app_name: "VSCode",
          window_title: "App.tsx",
          ocr_text: "ScreenSense timeline preview",
          diff_score: 0.4,
          redacted: false,
          tags: ["dev"],
        },
      ],
      total: 1,
      offset: 0,
      limit: 50,
    }),
    getFocus: vi.fn().mockResolvedValue({
      focus_score: 88.5,
      total_active_seconds: 1800,
      context_switches: 2,
      deep_work_minutes: 25,
      top_apps: { VSCode: 10, Terminal: 3 },
    }),
    getDigest: vi.fn().mockResolvedValue({
      date: "2026-12-31",
      summary: "Captured 1 frame with focus score 88.5.",
      highlights: ["Primary workspace: VSCode (10 captured frames)"],
      focus_score: 88.5,
      frame_count: 1,
    }),
    getRoutines: vi.fn().mockResolvedValue([
      {
        routine_id: "rtn-1",
        name: "Standup Prep",
        confidence: 0.9,
        steps: ["Open board", "Review PRs"],
        enabled: false,
      },
    ]),
    getPrivacyRules: vi.fn().mockResolvedValue({
      rules: [
        {
          rule_id: "r-1",
          pattern: "1Password",
          action: "block",
          scope: "app",
          enabled: true,
        },
      ],
      total: 1,
      privacy_paused: false,
    }),
    search: vi.fn().mockResolvedValue({
      query: "timeline",
      mode: "hybrid",
      hits: [
        {
          frame_id: "f-1",
          score: 0.92,
          app_name: "VSCode",
          window_title: "App.tsx",
          snippet: "ScreenSense timeline preview",
          timestamp: 1700000000,
        },
      ],
      total: 1,
    }),
    controlCapture: vi.fn().mockResolvedValue({
      capture_running: true,
      privacy_paused: true,
      action: "pause",
    }),
    setRoutineEnabled: vi.fn().mockResolvedValue({
      routine_id: "rtn-1",
      name: "Standup Prep",
      confidence: 0.9,
      steps: ["Open board", "Review PRs"],
      enabled: true,
    }),
    savePrivacyRule: vi.fn(),
    deletePrivacyRule: vi.fn(),
  } as unknown as ScreenSenseApi;
}

describe("App", () => {
  it("renders timeline frame loaded from API", async () => {
    const api = createMockApi();
    render(<App api={api} />);

    expect(await screen.findByText("ScreenSense timeline preview")).toBeTruthy();
    expect(screen.getByText("VSCode")).toBeTruthy();
  });

  it("switches to Focus tab and displays score", async () => {
    const api = createMockApi();
    render(<App api={api} />);

    await screen.findByText("ScreenSense timeline preview");
    fireEvent.click(screen.getByRole("button", { name: "Focus" }));

    expect(await screen.findByTestId("focus-score")).toHaveTextContent("88.5");
  });

  it("submits OCR search query", async () => {
    const api = createMockApi();
    render(<App api={api} />);

    await screen.findByText("ScreenSense timeline preview");
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    fireEvent.change(screen.getByLabelText("OCR search query"), {
      target: { value: "timeline" },
    });
    const form = screen.getByLabelText("OCR search query").closest("form");
    if (!form) throw new Error("Expected search form");
    fireEvent.submit(form);

    await waitFor(() => {
      expect(api.search).toHaveBeenCalledWith("timeline", { mode: "hybrid" });
    });
  });

  it("toggles privacy pause state", async () => {
    const api = createMockApi();
    render(<App api={api} />);

    await screen.findByText("ScreenSense timeline preview");
    fireEvent.click(screen.getByRole("button", { name: "Privacy" }));

    fireEvent.click(await screen.findByRole("button", { name: "Pause Capture" }));
    await waitFor(() => {
      expect(api.controlCapture).toHaveBeenCalledWith("pause");
    });
  });
});
