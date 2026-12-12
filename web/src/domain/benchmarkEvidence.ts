import type { Kpi, RunDocument } from "./types";

export function transcriptCaveat(run: Pick<RunDocument, "caveats">): string | undefined {
  return run.caveats.find((note) => /pseudo.wer/i.test(note));
}


export function isMeasuredKpi({ value }: Pick<Kpi, "value">): boolean {
  return Boolean(value) && !/^(?:n\/a|—|-)$/i.test(value);
}
