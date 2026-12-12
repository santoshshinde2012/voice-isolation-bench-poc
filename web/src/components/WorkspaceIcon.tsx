const PATHS = {
  menu: "M4 6h16M4 12h16M4 18h16",
  sidebar: "M4 5h16v14H4zM9 5v14",
  plus: "M12 5v14M5 12h14",
  compose: "M13.5 5.5l5 5M5 19l.75-4.25L16.5 4a1.4 1.4 0 0 1 2 0L20 5.5a1.4 1.4 0 0 1 0 2L9.25 18.25 5 19z",
  library: "M4 7h6l2 2h8v10H4zM4 7V5h6l2 2h6v2",
  search: "M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15zm5.25-2.25L21 21",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  download: "M12 3v12m-4-4 4 4 4-4M5 16v4h14v-4",
  audio: "M4 10v4m4-7v10m4-14v18m4-14v10m4-7v4",
  phone: "M6.5 3.5h3l1.5 5-2.5 1.5c1.2 2.7 2.8 4.3 5.5 5.5l1.5-2.5 5 1.5v3a2 2 0 0 1-2 2A15 15 0 0 1 4.5 5.5a2 2 0 0 1 2-2z",
  back: "M19 12H5m6-6-6 6 6 6",
};

export function WorkspaceIcon({ name, size = 20 }: { name: keyof typeof PATHS; size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d={PATHS[name]} />
    </svg>
  );
}
