import { useEffect, useState } from "react";
import type { BenchmarkDataSource } from "./data/BenchmarkDataSource";
import { StaticDemoError } from "./data/errors";
import type { Catalog, FormState, RunDocument, RunSummary } from "./domain/types";
import { AppHeader } from "./components/AppHeader";
import { ControlRail } from "./components/ControlRail";
import { TabNav } from "./components/TabNav";
import { TABS } from "./views/registry";

function blankForm(catalog: Catalog): FormState {
  return {
    budgetMs: 100,
    scenario: catalog.scenarios[0]?.id ?? "any",
    telephony: false,
    monthlyHours: catalog.defaultMonthlyHours,
    compliance: [],
    network: catalog.defaultNetwork,
    transcripts: "",
  };
}

function formFromRun(run: RunDocument): FormState {
  return { ...run.form, transcripts: "" };
}

export function App({ source }: { source: BenchmarkDataSource }) {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [run, setRun] = useState<RunDocument | null>(null);
  const [tab, setTab] = useState(TABS[0].id);
  const [form, setForm] = useState<FormState | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const [nextCatalog, nextRuns] = await Promise.all([source.catalog(), source.listRuns()]);
        if (cancelled) return;
        setCatalog(nextCatalog);
        setRuns(nextRuns);
        setForm(blankForm(nextCatalog));
        if (nextRuns[0]) {
          const document = await source.getRun(nextRuns[0].id);
          if (cancelled) return;
          setRun(document);
          setForm(formFromRun(document));
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load the benchmark.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [source]);

  async function openRun(id: string) {
    setNotice(null);
    const document = await source.getRun(id);
    setRun(document);
    setForm(formFromRun(document));
  }

  async function runPreset(name: string) {
    setBusy(true);
    setNotice(null);
    try {
      const document = await source.runPreset(name);
      setRun(document);
      setForm(formFromRun(document));
      setRuns(await source.listRuns());
    } catch (err) {
      setNotice(err instanceof StaticDemoError || err instanceof Error ? err.message : "The run failed.");
    } finally {
      setBusy(false);
    }
  }

  async function runUploads() {
    if (!form) return;
    setBusy(true);
    setNotice(null);
    try {
      const document = await source.runUploads({ files, form });
      setRun(document);
      setForm(formFromRun(document));
      setRuns(await source.listRuns());
      setFiles([]);
    } catch (err) {
      setNotice(err instanceof StaticDemoError || err instanceof Error ? err.message : "The run failed.");
    } finally {
      setBusy(false);
    }
  }

  const active = TABS.find((item) => item.id === tab) ?? TABS[0];

  return (
    <div className="flex h-screen flex-col bg-white text-ink">
      <AppHeader run={run} runs={runs} onSelectRun={(id) => void openRun(id)} />
      <div className="flex min-h-0 flex-1">
        {catalog && form ? (
          <ControlRail
            catalog={catalog}
            runs={runs}
            activeRunId={run?.id ?? ""}
            form={form}
            busy={busy}
            fileCount={files.length}
            notice={notice}
            onChange={setForm}
            onFiles={setFiles}
            onRun={() => void runUploads()}
            onPreset={(name) => void runPreset(name)}
            onSelectRun={(id) => void openRun(id)}
          />
        ) : (
          <aside className="w-[300px] shrink-0 border-r border-line bg-surface" />
        )}
        <main className="flex min-w-0 flex-1 flex-col">
          <div className="shrink-0 px-4 pb-2 pt-3">
            <TabNav tabs={TABS} active={active.id} onChange={setTab} />
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-4">
            {error ? <p className="text-[13px] text-[#991B1B]">{error}</p> : null}
            {run ? active.render(run) : <p className="text-[13px] text-body">Loading the saved benchmark…</p>}
          </div>
        </main>
      </div>
    </div>
  );
}
