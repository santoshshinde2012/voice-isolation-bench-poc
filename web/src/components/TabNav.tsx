export interface TabItem {
  id: string;
  label: string;
}

export function TabNav({
  tabs,
  active,
  onChange,
}: {
  tabs: TabItem[];
  active: string;
  onChange: (id: string) => void;
}) {
  return (
    <nav
      aria-label="Sections"
      className="flex w-max max-w-full flex-nowrap items-center gap-1 overflow-visible rounded-[10px] border border-line bg-surface p-1"
    >
      {tabs.map((tab) => {
        const selected = tab.id === active;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onChange(tab.id)}
            className={`whitespace-nowrap rounded-md px-2.5 py-[6px] text-[12.5px] leading-none ${
              selected
                ? "bg-navy font-semibold text-white shadow-[0_1px_2px_rgba(15,63,125,0.25)]"
                : "font-medium text-body hover:bg-[#EEF2F6] hover:text-ink"
            }`}
          >
            {tab.label}
          </button>
        );
      })}
    </nav>
  );
}
