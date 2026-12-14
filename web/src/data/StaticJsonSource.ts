import type { Catalog, RunDocument, RunSummary } from "../domain/types";
import type { SavedBenchmarks } from "./BenchmarkDataSource";
import { toSummary } from "../domain/runSummary";

async function readJson<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Missing static data ${url}`);
  return (await response.json()) as T;
}

/** Static demo mode: pre-exported JSON, no Python process. */
export class StaticJsonSource implements SavedBenchmarks {
  readonly mode = "static" as const;
  private readonly documents = new Map<string, Promise<RunDocument>>();

  catalog(): Promise<Catalog> {
    return readJson("/demo/catalog.json");
  }

  async listRuns(): Promise<RunSummary[]> {
    const index = await readJson<{ ids: string[] }>("/demo/index.json");
    const docs = await Promise.all(index.ids.map((id) => this.getRun(id)));
    return docs.map(toSummary);
  }

  getRun(id: string): Promise<RunDocument> {
    const saved = this.documents.get(id);
    if (saved) return saved;
    const request = readJson<RunDocument>(`/demo/runs/${encodeURIComponent(id)}.json`).catch((error) => {
      this.documents.delete(id);
      throw error;
    });
    this.documents.set(id, request);
    return request;
  }
}
