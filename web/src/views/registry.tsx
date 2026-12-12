import type { ReactNode } from "react";
import type { RunDocument } from "../domain/types";
import { ArchitectureView } from "./ArchitectureView";
import { CostView } from "./CostView";
import { FindingsView } from "./FindingsView";
import { FullTableView } from "./FullTableView";
import { ListenView } from "./ListenView";
import { OverviewView } from "./OverviewView";
import { ReadinessView } from "./ReadinessView";
import { TelephonyVadView } from "./TelephonyVadView";

export interface AppTab {
  id: string;
  label: string;
  render: (run: RunDocument) => ReactNode;
}

/** Open for a new section: add one entry. The shell does not switch on tab ids. */
export const TABS: AppTab[] = [
  { id: "overview", label: "Overview", render: (run) => <OverviewView run={run} /> },
  { id: "cost", label: "Cost at Scale", render: (run) => <CostView run={run} /> },
  { id: "readiness", label: "Readiness", render: (run) => <ReadinessView run={run} /> },
  { id: "architecture", label: "Architecture", render: (run) => <ArchitectureView run={run} /> },
  { id: "listen", label: "Listen", render: (run) => <ListenView run={run} /> },
  { id: "telephony", label: "Telephony & VAD", render: (run) => <TelephonyVadView run={run} /> },
  { id: "findings", label: "Findings", render: (run) => <FindingsView run={run} /> },
  { id: "table", label: "Full Table", render: (run) => <FullTableView run={run} /> },
];
