import type { NamedChoice, RunDocument, RunSummary } from "./types";

export const DEMO_ID = "enterprise-demo";

export function toSummary(run: RunDocument): RunSummary {
  return {
    id: run.id,
    created: run.created,
    headline: run.headline,
    scenario: run.scenario,
    fileCount: run.fileCount,
    recommendedLabel: run.hero?.label ?? "",
    recommendedPlacement: run.hero?.placementLabel ?? "",
    score: run.hero?.score ?? null,
  };
}

const day = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });
const time = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });

export function formatCreated(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? { day: value, time: "" }
    : { day: day.format(date), time: time.format(date) };
}

export function recordingCount(count: number) {
  return `${count} ${count === 1 ? "recording" : "recordings"}`;
}

export function environmentLabel(id: string, scenarios: readonly NamedChoice[]) {
  if (id === "any") return "General";
  const label = scenarios.find((item) => item.id === id)?.label ?? id.replaceAll("_", " ");
  return label.charAt(0).toUpperCase() + label.slice(1);
}

export function libraryEntries(runs: readonly RunSummary[], scenarios: readonly NamedChoice[]) {
  return runs.map((run) => {
    const demo = run.id === DEMO_ID;
    const environment = environmentLabel(run.scenario, scenarios);
    const title = demo ? "Krisp voice isolation demo"
      : run.scenario === "any" ? "General benchmark" : environment || "Benchmark";
    const { day, time } = formatCreated(run.created);
    const recordings = recordingCount(run.fileCount);
    const searchText = [title, environment, scenarios.find((item) => item.id === run.scenario)?.label, recordings,
      run.id, run.headline, run.recommendedLabel, run.recommendedPlacement, run.created, day, time, demo ? "sample" : ""]
      .join(" ").toLowerCase();
    return { run, demo, title, day, time, recordings, searchText };
  });
}

export type LibraryEntry = ReturnType<typeof libraryEntries>[number];

export function filterEntries(entries: LibraryEntry[], search: string, scenario: string, oldestFirst: boolean) {
  const terms = search.toLowerCase().trim().split(/\s+/).filter(Boolean);
  return entries.filter(({ run, searchText }) => (
    (!scenario || run.scenario === scenario) && terms.every((term) => searchText.includes(term))
  )).sort(({ run: a }, { run: b }) => {
    const left = Date.parse(a.created);
    const right = Date.parse(b.created);
    if (!Number.isFinite(left)) return Number.isFinite(right) ? 1 : 0;
    if (!Number.isFinite(right)) return -1;
    return oldestFirst ? left - right : right - left;
  });
}
