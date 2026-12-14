import type { DemoRoute } from "../data/demoCall";
import type { LiveAgentMode } from "../data/liveAgentStatus";

const ROUTE_HINTS: Record<LiveAgentMode, string> = {
  raw: "Original audio for voice detection and transcription.",
  isolated: "Krisp cleans the audio before every step.",
  split: "Clean audio for voice detection, original audio for transcription.",
};

const METRICS: { key: keyof DemoRoute["metrics"]; label: string; unit?: string }[] = [
  { key: "falseBargeIns", label: "False barge-ins" },
  { key: "bystanderWords", label: "Bystander words" },
  { key: "clippedWords", label: "Clipped words" },
  { key: "turnStartDelayMs", label: "Turn-start delay", unit: "ms" },
];

export function DemoRoutePicker({ routes, mode, disabled, onChange }: {
  routes: DemoRoute[];
  mode: LiveAgentMode;
  disabled: boolean;
  onChange: (mode: LiveAgentMode) => void;
}) {
  return (
    <>
      <fieldset className="demo-routes" disabled={disabled}>
        <legend className="sr-only">Demo call route</legend>
        {routes.map((item) => (
          <label key={item.mode} className="demo-route" data-selected={item.mode === mode}>
            <input type="radio" name="demo-route" value={item.mode} checked={item.mode === mode}
              onChange={() => onChange(item.mode)} />
            <strong>{item.label}</strong>
            <span>{ROUTE_HINTS[item.mode]}</span>
          </label>
        ))}
      </fieldset>
      <div className="demo-compare" role="region" aria-label="Same call on each route" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th scope="col">Same call</th>
              {routes.map((item) => (
                <th scope="col" key={item.mode} data-selected={item.mode === mode}>
                  {item.label}{item.mode === mode && <span className="sr-only"> (selected)</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {METRICS.map((metric) => (
              <tr key={metric.key}>
                <th scope="row">{metric.label}</th>
                {routes.map((item) => (
                  <td key={item.mode} data-selected={item.mode === mode}>
                    {item.metrics[metric.key]}{metric.unit ? ` ${metric.unit}` : ""}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
