import type { BenchmarkDataSource } from "./BenchmarkDataSource";
import { LiveApiSource } from "./LiveApiSource";
import { StaticJsonSource } from "./StaticJsonSource";

/** Composition root for the data layer. `auto` uses the API when it answers. */
export async function createDataSource(): Promise<BenchmarkDataSource> {
  const forced = import.meta.env.VITE_DATA_MODE;
  if (forced === "static") return new StaticJsonSource();
  if (forced === "live") return new LiveApiSource();
  try {
    const response = await fetch("/api/health", { signal: AbortSignal.timeout(800) });
    if (response.ok) return new LiveApiSource();
  } catch {
    /* static hosting has no API */
  }
  return new StaticJsonSource();
}
