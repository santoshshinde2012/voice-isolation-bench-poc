import type { KrispMode, Catalog, RunDocument, RunRequest, RunSummary } from "../domain/types";

/** Read and run port. Views depend on RunDocument, not on this interface. */
export interface BenchmarkReader {
  catalog(): Promise<Catalog>;
  listRuns(): Promise<RunSummary[]>;
  getRun(id: string): Promise<RunDocument>;
}

export interface BenchmarkRunner {
  runUploads(request: RunRequest): Promise<RunDocument>;
  runPreset(name: string, krisp?: KrispMode): Promise<RunDocument>;
}

export interface SavedBenchmarks extends BenchmarkReader {
  readonly mode: "static";
}

export interface LocalBenchmarks extends BenchmarkReader, BenchmarkRunner {
  readonly mode: "live";
}

export type BenchmarkDataSource = SavedBenchmarks | LocalBenchmarks;
