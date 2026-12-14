import { useEffect, useRef, useState } from "react";
import type { BenchmarkRunner } from "../data/BenchmarkDataSource";
import { availableKrispMode, newBenchmarkDraft } from "../domain/benchmarkDraft";
import type { Catalog, FormState, RunDocument } from "../domain/types";
import { describeError } from "./useBenchmarks";

/** Keep the draft and any in-flight submission alive while browsing other screens. */
export function useBenchmarkDraft(catalog: Catalog | null, runner: BenchmarkRunner | null,
  onSuccess: (run: RunDocument) => void) {
  const [form, setForm] = useState<FormState | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [scoring, setScoring] = useState(false);
  const submitting = useRef(false);

  useEffect(() => {
    if (!catalog || !runner) return;
    setForm((current) => {
      if (!current) return newBenchmarkDraft(catalog);
      if (current.krisp !== "off" && current.krisp !== availableKrispMode(catalog.krisp)) {
        return { ...current, krisp: "off" };
      }
      return current;
    });
  }, [catalog, runner]);

  async function submit(preset?: string) {
    if (!runner || !form || submitting.current) return;
    submitting.current = true;
    setScoring(true);
    setError(null);
    try {
      const result = preset === undefined
        ? await runner.runUploads({ files, form })
        : await runner.runPreset(preset, form.krisp);
      if (preset === undefined) {
        setFiles([]);
        setForm({ ...form, transcripts: "" });
      }
      onSuccess(result);
    } catch (err) {
      setError(describeError(err));
    } finally {
      submitting.current = false;
      setScoring(false);
    }
  }

  return { form, files, setForm, setFiles, error, scoring, submit };
}
