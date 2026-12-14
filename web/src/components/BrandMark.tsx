import { useId } from "react";

export function BrandMark() {
  const gradient = useId();
  return (
    <svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true" className="shrink-0">
      <defs>
        <linearGradient id={gradient} x1="2" y1="30" x2="31" y2="3" gradientUnits="userSpaceOnUse">
          <stop stopColor="#4338ca" />
          <stop offset="1" stopColor="#7668f5" />
        </linearGradient>
      </defs>
      <rect width="36" height="36" rx="10" fill={`url(#${gradient})`} />
      <path d="M8 16v4m5-9v14m5-18v22m5-16v10m5-8v6" stroke="#fff" strokeWidth="2.45" strokeLinecap="round" />
    </svg>
  );
}
