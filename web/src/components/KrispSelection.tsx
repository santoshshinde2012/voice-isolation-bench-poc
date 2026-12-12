import { useId } from "react";
import { availableKrispMode } from "../domain/benchmarkDraft";
import type { Catalog, KrispMode } from "../domain/types";

export function KrispSelection({
  status, value, busy, onChange,
}: {
  status: Catalog["krisp"];
  value: KrispMode;
  busy: boolean;
  onChange: (value: KrispMode) => void;
}) {
  const descriptionId = useId();
  const mode = availableKrispMode(status);
  const ready = mode === "live";
  const published = mode === "published";
  const offline = mode === "cached";
  const selected = value === mode;
  const note = selected && (
    ready ? "Uncached audio is sent to Krisp and may use API credits."
      : offline ? "Uses available output cached on this machine."
        : "Published output applies to matching benchmark recordings."
  );

  if (mode === "off") return <span className="composer-provider-status">Krisp unavailable</span>;

  return (
    <div className="composer-provider">
      <label className="composer-option">
        <input type="checkbox" checked={selected} disabled={busy}
          aria-describedby={note ? descriptionId : undefined}
          onChange={(event) => onChange(event.target.checked ? mode : "off")} />
        <span>Include Krisp</span>
        {published && <small>Published</small>}
        {offline && <small>Cached</small>}
      </label>
      {note && (
        <p id={descriptionId} className="composer-provider-note">
          {note}
          {published && <> Set <code>KRISP_API_KEY</code> in <code>.env</code> and restart for live Krisp.</>}
        </p>
      )}
    </div>
  );
}
