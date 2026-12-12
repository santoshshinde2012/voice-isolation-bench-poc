import type { KrispMode, Catalog, RunDocument, RunRequest, RunSummary } from "../domain/types";
import type { BenchmarkDataSource } from "./BenchmarkDataSource";
import { ApiError } from "./errors";

async function readJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    let message = response.statusText || "Request failed";
    try {
      const body = (await response.json()) as { error?: string };
      if (body.error) message = body.error;
    } catch {
      /* the body was not JSON */
    }
    throw new ApiError(message, response.status);
  }
  return (await response.json()) as T;
}

/** Live mode: the Python JSON API on the same origin. */
export class LiveApiSource implements BenchmarkDataSource {
  readonly mode = "live" as const;

  catalog(): Promise<Catalog> {
    return readJson("/api/catalog");
  }

  listRuns(): Promise<RunSummary[]> {
    return readJson("/api/runs");
  }

  getRun(id: string): Promise<RunDocument> {
    return readJson(`/api/runs/${encodeURIComponent(id)}`);
  }

  runPreset(name: string, krisp?: KrispMode): Promise<RunDocument> {
    const query = krisp ? `?krisp=${encodeURIComponent(krisp)}` : "";
    return readJson(`/api/presets/${encodeURIComponent(name)}${query}`, { method: "POST" });
  }

  runUploads(request: RunRequest): Promise<RunDocument> {
    const body = new FormData();
    for (const file of request.files) body.append("files", file);
    const form = request.form;
    body.set("scenario", form.scenario);
    body.set("budget_ms", String(form.budgetMs));
    body.set("telephony", form.telephony ? "true" : "false");
    body.set("monthly_hours", String(form.monthlyHours));
    body.set("network", form.network);
    body.set("krisp", form.krisp);
    body.set("transcripts", form.transcripts);
    for (const item of form.compliance) body.append("compliance", item);
    return readJson("/api/runs", { method: "POST", body });
  }
}
