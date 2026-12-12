import { workspaceHref } from "../domain/workspaceRoute";
import "./result-views.css";

export interface TabItem {
  id: string;
  label: string;
  inDetails?: boolean;
}

export function TabNav({ tabs, active, runId, onChange }: {
  tabs: TabItem[];
  active: string;
  runId: string;
  onChange: (id: string) => void;
}) {
  const section = tabs.some((tab) => tab.id === active && tab.inDetails) ? "details" : active;
  return (
    <nav aria-label="Benchmark results" className="result-nav">
      {tabs.filter((tab) => !tab.inDetails).map((tab) => (
        <a key={tab.id}
          href={workspaceHref({ screen: "results", runId, view: tab.id })}
          aria-current={section === tab.id ? "page" : undefined}
          onClick={(event) => {
            if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            onChange(tab.id);
          }}>
          {tab.label}
        </a>
      ))}
    </nav>
  );
}
