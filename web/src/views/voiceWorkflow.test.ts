import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { AppHeader } from "../components/AppHeader";
import { LiveAgentControls } from "../components/LiveAgentLauncher";
import { CallsApiError, type CallDetail } from "../data/callsApi";
import { parseLiveAgentStatus } from "../data/liveAgentStatus";
import { CallDetails, CallHistory, CallsView } from "./CallsView";

const startedAt = "2026-12-12T10:00:00Z";
const call: CallDetail = {
  id: "pilot+1",
  startedAt,
  endedAt: null,
  status: "in_progress",
  transcript: [{ speaker: "caller", text: "Please send the quote.", timestamp: startedAt }],
  summary: null,
};

const idle = { loading: false, error: null, refresh: vi.fn() };

describe("call history and records", () => {
  it("renders the empty-state call action and addressable call records", () => {
    const onOpen = vi.fn();
    const empty = renderToStaticMarkup(createElement(CallHistory, { onOpen, load: { ...idle, value: [] } }));
    expect(empty).toContain("No calls yet");
    expect(empty).toContain('href="/?screen=live-test"');
    expect(empty).toContain(">Refresh</button>");

    const list = renderToStaticMarkup(createElement(CallHistory, {
      onOpen, load: { ...idle, value: [{ id: call.id, startedAt, endedAt: null, status: "in_progress", summary: null }] },
    }));
    expect(list).toContain('href="/?screen=calls&amp;call=pilot%2B1"');
    expect(list).toContain("In progress");
  });

  it("shows pending work and keeps the transcript available when note generation fails", () => {
    const pending = renderToStaticMarkup(createElement(CallDetails, {
      load: { ...idle, value: { ...call, status: "summarizing" } },
    }));
    expect(pending).toContain("Preparing notes");
    expect(pending).toContain(">Refresh</button>");
    expect(pending).not.toContain("Download notes");

    const failed = renderToStaticMarkup(createElement(CallDetails, {
      load: { ...idle, value: { ...call, status: "failed", failureMessage: "Stored transcript is available." } },
    }));
    expect(failed).toContain("Stored transcript is available.");
    expect(failed).toContain('<details class="bench-panel call-transcript" open="">');
    expect(failed).toContain("Please send the quote.");
    expect(failed).not.toContain("Download notes");
  });

  it("renders downloadable completed notes and actionable retry after a lookup failure", () => {
    const complete = renderToStaticMarkup(createElement(CallDetails, {
      load: {
        ...idle,
        value: {
          ...call,
          status: "complete",
          summary: {
            overview: "Quote requested",
            notes: ["Confirm the scope"],
            actions: [{ task: "Send the quote", owner: "Avery", dueDate: "2026-12-19" }],
          },
        },
      },
    }));
    expect(complete).toContain("Quote requested");
    expect(complete).toContain("Confirm the scope");
    expect(complete).toContain("<p>Send the quote</p><small>Owner Avery · Due 2026-12-19</small>");
    expect(complete).toContain('href="/api/calls/pilot%2B1/notes.md" download="call-notes.md"');
    expect(complete).toContain('<details class="bench-panel call-transcript">');

    const missing = renderToStaticMarkup(createElement(CallDetails, {
      load: { ...idle, value: null, error: new CallsApiError(404, "Missing") },
    }));
    expect(missing).toContain("This call could not be found.");
    expect(missing).toContain(">Refresh</button>");
  });
});

describe("live test and local navigation", () => {
  it("shows setup while offline and offers an in-page call with the selected routing", () => {
    const props = { isStatic: false, mode: "split" as const, onModeChange: vi.fn(),
      onRetry: vi.fn(), onFinished: vi.fn() };
    const offline = renderToStaticMarkup(createElement(LiveAgentControls, { ...props, status: { destinations: [] } }));
    expect(offline).toContain("Check again");
    expect(offline).toContain("make live-agent MODE=split");
    expect(offline).not.toContain("Start call");

    const status = parseLiveAgentStatus({
      available: true,
      modeUrls: { raw: "http://127.0.0.1:7862/client", split: "http://127.0.0.1:7865/client" },
    });
    const online = renderToStaticMarkup(createElement(LiveAgentControls, { ...props, status }));
    expect(online).toContain('<option value="split" selected="">Krisp split path</option>');
    expect(online).toContain('data-state="idle"');
    expect(online).toContain("Start call");
    expect(online).toContain("Your transcript and notes appear in Calls");
    expect(online).not.toContain('<option value="isolated">');
  });

  it("renders accessible local navigation and a read-only static deep link", () => {
    const props = {
      route: { screen: "calls" as const }, canStart: false, busy: false, expanded: false,
      onToggle: vi.fn(), onNavigate: vi.fn(),
    };
    const local = renderToStaticMarkup(createElement(AppHeader, { ...props, showLocalTools: true }));
    expect(local).toContain('href="/?screen=calls" aria-label="Calls" title="Calls" aria-current="page"');
    expect(local).toContain('href="/?screen=live-test"');

    const staticHeader = renderToStaticMarkup(createElement(AppHeader, { ...props, showLocalTools: false }));
    expect(staticHeader).not.toContain("?screen=calls");
    expect(staticHeader).not.toContain("?screen=live-test");
    const staticCalls = renderToStaticMarkup(createElement(CallsView, { isStatic: true, onOpen: vi.fn() }));
    expect(staticCalls).toContain("Call history is available in the local workspace.");
  });
});
