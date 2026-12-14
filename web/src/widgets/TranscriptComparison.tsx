import type { DiffView, ScatterPoint } from "../domain/types";

const TOKEN: Record<string, string> = {
  ok: "tok tok-ok",
  missing: "tok tok-missing",
  wrong: "tok tok-wrong",
  extra: "tok tok-extra",
  bystander: "tok tok-bystander",
  hallucination: "tok tok-hallucination",
};

const TOKEN_DESCRIPTION: Record<string, string> = {
  missing: "Dropped word",
  wrong: "Wrong word",
  extra: "Extra word",
  bystander: "Bystander word",
  hallucination: "Word in silence",
};

export function TranscriptComparison({ diffs, points }: { diffs: DiffView[]; points: ScatterPoint[] }) {
  // Different routes can use the same isolation model.
  const placements = new Map(points.map((point) => [point.id, point.placementLabel]));
  return (
    <section className="bench-panel listen-transcripts">
      <h3>Transcript comparison</h3>
      {diffs.length === 0
        ? <p className="text-body mt-1">No transcript comparison for this recording.</p>
        : <>
          <div className="listen-legend" aria-label="Transcript annotations" role="group">
            <span className="tok tok-missing">Dropped</span>
            <span className="tok tok-wrong">Wrong or extra</span>
            <span className="tok tok-bystander">Bystander</span>
            <span className="tok tok-hallucination">Words in silence</span>
          </div>
          <div className="listen-grid">
            {diffs.map((diff) => (
              <article key={diff.configId} className="listen-transcript">
                <h4>{diff.label}</h4>
                {placements.get(diff.configId) && <p className="listen-placement">{placements.get(diff.configId)}</p>}
                <p className="listen-transcript-tally">{diff.summary}</p>
                <p className="listen-transcript-text">
                  {diff.tokens.map((token, position) => (
                    <span key={position} className={TOKEN[token.tag] ?? "tok tok-ok"}>
                      {TOKEN_DESCRIPTION[token.tag] && <span className="sr-only">{TOKEN_DESCRIPTION[token.tag]}{" "}</span>}
                      {token.text}{" "}
                    </span>
                  ))}
                </p>
              </article>
            ))}
          </div>
        </>}
    </section>
  );
}
