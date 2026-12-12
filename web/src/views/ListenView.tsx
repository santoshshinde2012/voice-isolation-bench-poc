import type { RunDocument } from "../domain/types";
import { SectionHead } from "../components/SectionHead";

const TOKEN: Record<string, string> = {
  ok: "tok tok-ok",
  missing: "tok tok-missing",
  wrong: "tok tok-wrong",
  extra: "tok tok-extra",
  bystander: "tok tok-bystander",
  hallucination: "tok tok-hallucination",
};

export function ListenView({ run }: { run: RunDocument }) {
  const file = run.listen[0];
  if (!file) {
    return <p className="rounded-xl border border-line bg-white p-4 text-[13px] text-body">No listening samples in this run.</p>;
  }
  const featured = file.players.filter((player) => player.role === "raw" || player.role === "recommended");
  const shown = featured.length ? featured : file.players.slice(0, 2);
  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-3">
        {shown.map((player) => (
          <section key={player.option} className="rounded-xl border border-line bg-white px-4 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
            <SectionHead
              title={player.label}
              subtitle={player.recommended ? "Isolated sample" : "Unprocessed caller audio"}
            />
            {player.url ? (
              <audio controls preload="none" src={player.url} className="mt-2 w-full" />
            ) : (
              <p className="mt-2 text-[13px] text-muted">Audio is not available for this option.</p>
            )}
          </section>
        ))}
      </div>
      <section className="rounded-xl border border-line bg-white px-4 py-3">
        <SectionHead title="Transcript diff" subtitle={file.file} />
        <div className="mb-3 flex flex-wrap gap-2 text-[11px] text-body">
          <span className="tok tok-missing">dropped</span>
          <span className="tok tok-wrong">wrong or extra</span>
          <span className="tok tok-bystander">bystander</span>
          <span className="tok tok-hallucination">silence</span>
        </div>
        <div className="grid grid-cols-2 gap-4">
          {file.diffs.map((diff) => (
            <div key={diff.configId}>
              <h4 className="text-[13px] font-semibold text-ink">
                {diff.label} <span className="font-medium text-muted">{diff.configId}</span>
              </h4>
              <p className="text-[11px] text-muted">{diff.summary}</p>
              <p className="mt-2 text-[14px] leading-7">
                {diff.tokens.map((token, index) => (
                  <span key={`${token.tag}-${token.text}-${index}`} className={TOKEN[token.tag] ?? "tok tok-ok"}>
                    {token.text}
                  </span>
                ))}
              </p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
