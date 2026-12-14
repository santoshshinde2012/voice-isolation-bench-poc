const PATHS = {
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  headset: "M3 14v-2a9 9 0 0 1 18 0v5a4 4 0 0 1-4 4h-4M3 13h4v6H5a2 2 0 0 1-2-2zM21 13h-4v5h3",
  headphones: "M3 15v-3a9 9 0 0 1 18 0v3M3 14h4v7H5a2 2 0 0 1-2-2zM21 14h-4v7h2a2 2 0 0 0 2-2z",
  mic: "M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0zM5 10v1a7 7 0 0 0 14 0v-1M12 18v3m-3 0h6",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM9 9a3 3 0 1 1 5 2.3c-1 .7-2 1.2-2 2.7m0 3h.01",
  close: "M6 6l12 12M18 6 6 18",
  right: "M9 5l7 7-7 7",
  down: "M6 9l6 6 6-6",
  sort: "M12 4v16m-6-6 6 6 6-6",
  filter: "M3 7h4m4 0h10M3 17h10m4 0h4M7 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0m6 10a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
  office: "M5 21V3h10v18m0-12h5v12M3 21h19M9 7h2m-2 4h2m-2 4h2",
  flask: "M9 3h6m-5 0v7L4 19a1.3 1.3 0 0 0 1.2 2h13.6a1.3 1.3 0 0 0 1.2-2l-6-9V3M8 14h8",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM12 6v6l4 2",
  history: "M3 11a9 9 0 1 1 2 7M3 4v7h6M12 7v5l3 2",
  layers: "M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5",
  check: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM7.5 12l3 3 6-6",
  text: "M4 5h16M4 10h12M4 15h16M4 20h9",
  users: "M14 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM3 20v-1a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v1M17 5a4 4 0 0 1 0 7m2 3a5 5 0 0 1 3 5",
  sidebar: "M4 5h16v14H4zM9 5v14",
  plus: "M12 5v14M5 12h14",
  library: "M4 7h6l2 2h8v10H4zM4 7V5h6l2 2h6v2",
  search: "M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15zm5.25-2.25L21 21",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  download: "M12 3v12m-4-4 4 4 4-4M5 16v4h14v-4",
  audio: "M4 10v4m4-7v10m4-14v18m4-14v10m4-7v4",
  phone: "M6.5 3.5h3l1.5 5-2.5 1.5c1.2 2.7 2.8 4.3 5.5 5.5l1.5-2.5 5 1.5v3a2 2 0 0 1-2 2A15 15 0 0 1 4.5 5.5a2 2 0 0 1 2-2z",
  back: "M19 12H5m6-6-6 6 6 6",
};

export type IconName = keyof typeof PATHS;

export function WorkspaceIcon({ name, size = 20 }: { name: IconName; size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d={PATHS[name]} />
    </svg>
  );
}
