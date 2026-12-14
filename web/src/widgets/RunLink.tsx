import type { ReactNode } from "react";
import { workspaceHref } from "../domain/workspaceRoute";

/** Keep deep links, keyboard activation and opening a new tab native. */
export function RunLink({ runId, view = "overview", onNavigate, className, label, children }: {
  runId: string;
  view?: string;
  onNavigate?: (view: string) => void;
  className?: string;
  label?: string;
  children: ReactNode;
}) {
  return (
    <a href={workspaceHref({ screen: "results", runId, view })} className={className}
      aria-label={label} title={label}
      onClick={(event) => {
        if (!onNavigate || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        onNavigate(view);
      }}>
      {children}
    </a>
  );
}
