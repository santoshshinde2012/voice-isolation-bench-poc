export function ScoreGauge({ score }: { score: number | null }) {
  const radius = 30;
  const circ = 2 * Math.PI * radius;
  const frac = score == null ? 0 : Math.min(1, Math.max(0, score));
  const text = score == null ? "n/a" : score.toFixed(3);
  return (
    <div className="flex shrink-0 flex-col items-center">
      <svg width="84" height="84" viewBox="0 0 84 84" role="img" aria-label={`Score ${text}`}>
        <circle cx="42" cy="42" r={radius} fill="none" stroke="#E2E8F0" strokeWidth="7" />
        <circle
          className="gauge-arc"
          cx="42"
          cy="42"
          r={radius}
          fill="none"
          stroke="#0F3F7D"
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={`${frac * circ} ${circ}`}
          style={{ ["--gauge-circ" as string]: `${circ}px` }}
        />
        <text
          x="42"
          y="46"
          textAnchor="middle"
          className="num"
          fontSize="15"
          fontWeight="700"
          fill="#0F172A"
          fontFamily="Inter, ui-sans-serif, system-ui"
        >
          {text}
        </text>
      </svg>
      <span className="text-[11px] font-medium text-muted">Score · 1 = best here</span>
    </div>
  );
}
