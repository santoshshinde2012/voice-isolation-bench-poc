import { useEffect, useState } from "react";
import type { BenchmarkReader } from "../data/BenchmarkDataSource";
import { toSummary } from "../domain/runSummary";
import type { Catalog, RunDocument, RunSummary } from "../domain/types";

export function describeError(error: unknown) {
  return error instanceof Error ? error.message : "An unexpected error occurred. Try again.";
}

/** The catalog and library can fail independently. A direct results link needs neither. */
export function useBenchmarks(source: BenchmarkReader) {
  const [sequence, setSequence] = useState(0);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void Promise.allSettled([source.catalog(), source.listRuns()]).then(([choices, history]) => {
      if (cancelled) return;
      const problems = [];
      if (choices.status === "fulfilled") setCatalog(choices.value);
      else problems.push(describeError(choices.reason));
      if (history.status === "fulfilled") setRuns(history.value);
      else problems.push(describeError(history.reason));
      setError(problems.join(" ") || null);
      setLoading(false);
    });
    return () => { cancelled = true; };
  }, [source, sequence]);

  function retry() {
    setLoading(true);
    setSequence((value) => value + 1);
  }

  function add(run: RunDocument) {
    setRuns((current) => [toSummary(run), ...current.filter((item) => item.id !== run.id)]);
  }

  return { catalog, runs, loading, error, retry, add };
}

export function useRun(source: Pick<BenchmarkReader, "getRun">, id?: string) {
  const [run, setRun] = useState<RunDocument | null>(null);
  const [failure, setFailure] = useState<{ id: string; message: string } | null>(null);
  const [sequence, setSequence] = useState(0);

  useEffect(() => {
    if (!id || id === run?.id) return;
    let cancelled = false;
    setFailure(null);
    void source.getRun(id).then(
      (value) => {
        if (cancelled) return;
        if (value.id === id) setRun(value);
        else setFailure({ id, message: "The server returned a different benchmark." });
      },
      (error: unknown) => { if (!cancelled) setFailure({ id, message: describeError(error) }); },
    );
    return () => { cancelled = true; };
  }, [source, id, run?.id, sequence]);

  const selected = run?.id === id ? run : null;
  const error = !selected && failure?.id === id ? failure?.message : null;
  return { selected, error, setRun, retry: () => setSequence((value) => value + 1) };
}
