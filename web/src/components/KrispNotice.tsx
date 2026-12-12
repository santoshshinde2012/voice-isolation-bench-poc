import type { RunDocument } from "../domain/types";

export function KrispNotice({ run }: { run: RunDocument }) {
  if (!run.krisp) return <>unspecified</>;
  if (run.krisp.mode === "not_included") return <>not included</>;

  const label = {
    api: "API comparison",
    cache_only: "cached API output",
    published: "published output",
  }[run.krisp.mode];

  return <>{run.krisp.measured ? label : "not measured"}</>;
}
