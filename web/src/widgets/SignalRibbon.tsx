import { memo, useId } from "react";

// Decorative line art only. It never represents a recording or a measured series.
const lines = Array.from({ length: 44 }, (_, index) => {
  const f = index / 43;
  return `M-8 ${126 - 14 * f}
    C90 ${129 - 35 * f} 126 ${62 + 125 * f} 196 ${113 + 17 * f}
    S${268 + f * 60} ${208 - 191 * f} ${345 + f * 55} ${113 + 15 * f}
    S${475 - f * 42} ${-32 + 292 * f} ${532 + f * 52} ${119 - 26 * f}
    S${640 + f * 100} ${175 - 143 * f} 782 ${62 + 122 * f}`;
});

export const SignalRibbon = memo(function SignalRibbon() {
  const id = useId();
  return (
    <svg className="signal-ribbon" aria-hidden="true" viewBox="0 0 720 236" preserveAspectRatio="none">
      <defs>
        <linearGradient id={id}>
          <stop stopColor="#a094ff" stopOpacity="0" />
          <stop offset=".27" stopColor="#8873fa" stopOpacity=".58" />
          <stop offset=".56" stopColor="#6245ee" />
          <stop offset=".72" stopColor="#7e41f7" />
          <stop offset=".93" stopColor="#4584fb" />
          <stop offset="1" stopColor="#3ba7fa" />
        </linearGradient>
      </defs>
      <g fill="none" stroke={`url(#${id})`} strokeWidth="1.15">
        {lines.map((d, i) => <path key={i} d={d} opacity={.32 + .55 * Math.abs(i / 21.5 - 1)} />)}
      </g>
    </svg>
  );
});
