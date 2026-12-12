import type { Catalog, RunDocument, RunSummary } from "../domain/types";
import type { BenchmarkDataSource } from "./BenchmarkDataSource";
import { StaticDemoError } from "./errors";

async function readJson<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Missing static data ${url}`);
  return (await response.json()) as T;
}

function summary(doc: RunDocument): RunSummary {
  return {
    id: doc.id,
    headline: doc.headline,
    scenario: doc.scenario,
    created: doc.created,
    recommendedLabel: doc.hero?.label ?? "",
    recommendedPlacement: doc.hero?.placementLabel ?? "",
    score: doc.hero?.score ?? null,
    fileCount: doc.fileCount,
  };
}

/** Static demo mode: pre-exported JSON, no Python process. */
export class StaticJsonSource implements BenchmarkDataSource {
  readonly mode = "static" as const;

  catalog(): Promise<Catalog> {
    return readJson("/demo/catalog.json");
  }

  async listRuns(): Promise<RunSummary[]> {
    const index = await readJson<{ ids: string[] }>("/demo/index.json");
    const docs = await Promise.all(index.ids.map((id) => this.getRun(id)));
    return docs.map(summary);
  }

  getRun(id: string): Promise<RunDocument> {
    return readJson(`/demo/runs/${encodeURIComponent(id)}.json`);
  }

  runUploads(): Promise<RunDocument> {
    return Promise.reject(new StaticDemoError());
  }

  runPreset(): Promise<RunDocument> {
    return Promise.reject(new StaticDemoError());
  }
}
