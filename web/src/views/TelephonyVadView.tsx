import { DataTable, type Column } from "../components/DataTable";
import { SectionHead } from "../components/SectionHead";
import type { RunDocument, TelephonyRow, VadRow } from "../domain/types";

const TEL: Column<TelephonyRow>[] = [
  { key: "rank", header: "Rank", render: (row) => row.rank || "—" },
  { key: "label", header: "Option", render: (row) => <span className="font-semibold">{row.label}</span> },
  { key: "place", header: "Placement", render: (row) => row.placementLabel },
  { key: "score", header: "Score", align: "right", render: (row) => row.score },
  { key: "wer", header: "WER %", align: "right", render: (row) => row.werPct },
  { key: "fbi", header: "False barge-ins/min", align: "right", render: (row) => row.falseBargeInsPerMin },
  { key: "by", header: "Bystander words/min", align: "right", render: (row) => row.bystanderPerMin },
  { key: "miss", header: "Missed %", align: "right", render: (row) => row.missPct },
  { key: "delay", header: "Delay ms", align: "right", render: (row) => row.turnDelayMs },
];

const VAD: Column<VadRow>[] = [
  { key: "label", header: "Stream", render: (row) => <span className="font-semibold">{row.label}</span> },
  { key: "th", header: "Threshold", align: "right", render: (row) => row.threshold },
  { key: "miss", header: "Missed %", align: "right", render: (row) => row.missPct },
  { key: "fbi", header: "False barge-ins/min", align: "right", render: (row) => row.falseBargeInsPerMin },
  { key: "cost", header: "Cost", align: "right", render: (row) => row.cost },
  { key: "cfg", header: "Configured", render: (row) => row.configured || "—" },
  { key: "best", header: "Best", render: (row) => row.best || "—" },
];

export function TelephonyVadView({ run }: { run: RunDocument }) {
  return (
    <div className="flex flex-col gap-3">
      <section className="rounded-xl border border-line bg-white px-3 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <SectionHead title={run.telephony.title} subtitle="G.711 8 kHz channel, then back to 16 kHz" />
        <p className="mb-3 text-[13px] leading-snug text-body">{run.telephony.text}</p>
        {run.telephony.rows.length ? (
          <DataTable columns={TEL} rows={run.telephony.rows} rowKey={(row) => `${row.rank}-${row.label}`} highlight={(row) => row.rank === "1"} />
        ) : null}
      </section>
      <section className="rounded-xl border border-line bg-white px-3 py-3">
        <SectionHead title="VAD threshold sweep" subtitle="Configured threshold versus the lowest cost" />
        <p className="mb-3 text-[13px] leading-snug text-body">{run.vad.intro}</p>
        <DataTable
          columns={VAD}
          rows={run.vad.rows}
          rowKey={(row, index) => `${row.label}-${row.threshold}-${index}`}
          highlight={(row) => row.best === "yes"}
        />
      </section>
    </div>
  );
}
