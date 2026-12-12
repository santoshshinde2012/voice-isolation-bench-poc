import type { RunDocument, RunSummary } from "../domain/types";
import { BrandMark } from "./BrandMark";

export function AppHeader({
  run,
  runs,
  onSelectRun,
}: {
  run: RunDocument | null;
  runs: RunSummary[];
  onSelectRun: (id: string) => void;
}) {
  const score = run?.hero?.score;
  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-line border-t-[3px] border-t-navy bg-white px-4">
      <div className="flex min-w-0 items-center gap-3">
        <BrandMark />
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h1 className="truncate text-[18px] font-bold tracking-tight text-ink">Voice Isolation Picker</h1>
            <span className="shrink-0 rounded-full border border-[#BFDBFE] bg-[#EFF6FF] px-2 py-0.5 text-[11px] font-semibold text-navy">
              Enterprise Benchmark
            </span>
          </div>
          <p className="truncate text-[12px] text-body">Which isolation step belongs in front of your voice agent.</p>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <label className="sr-only" htmlFor="run-select">
          Saved run
        </label>
        <select
          id="run-select"
          value={run?.id ?? ""}
          onChange={(event) => onSelectRun(event.target.value)}
          className="h-8 max-w-[240px] rounded-full border border-line bg-surface px-3 text-[12px] font-medium text-ink"
        >
          {runs.map((item) => (
            <option key={item.id} value={item.id}>
              {item.id}
            </option>
          ))}
        </select>
        {run ? (
          <div className="inline-flex h-8 items-center gap-2 rounded-full border border-line bg-surface px-3 text-[12px] text-[#334155]">
            <i className="h-2 w-2 rounded-full bg-[#16A34A] shadow-[0_0_0_3px_#DCFCE7]" />
            <span className="num whitespace-nowrap">
              {run.fileCount} files · {run.scenario}
              {score != null ? ` · ${score.toFixed(3)}` : ""}
            </span>
          </div>
        ) : null}
      </div>
    </header>
  );
}
