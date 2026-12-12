import type { Catalog, RunDocument, RunRequest, RunSummary } from "../domain/types";

/** Read and run port. Views depend on RunDocument, not on this interface. */
export interface BenchmarkReader {
  catalog(): Promise<Catalog>;
  listRuns(): Promise<RunSummary[]>;
  getRun(id: string): Promise<RunDocument>;
}

export interface BenchmarkRunner {
  runUploads(request: RunRequest): Promise<RunDocument>;
  runPreset(name: string): Promise<RunDocument>;
}

export interface BenchmarkDataSource extends BenchmarkReader, BenchmarkRunner {
  readonly mode: "live" | "static";
}
