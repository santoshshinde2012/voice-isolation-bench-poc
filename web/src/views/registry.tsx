import type { ReactNode } from "react";
import type { TabItem } from "../components/TabNav";
import type { RunDocument } from "../domain/types";
import { ArchitectureView } from "./ArchitectureView";
import { CostView } from "./CostView";
import { DetailsView } from "./DetailsView";
import { ExportsView } from "./ExportsView";
import { FindingsView } from "./FindingsView";
import { FullTableView } from "./FullTableView";
import { ListenView } from "./ListenView";
import { OverviewView } from "./OverviewView";
import { ReadinessView } from "./ReadinessView";
import { TelephonyVadView } from "./TelephonyVadView";

export interface AppTab extends TabItem {
  render: (run: RunDocument, onNavigate?: (id: string) => void) => ReactNode;
}

export const TABS: AppTab[] = [
  { id: "overview", label: "Result", render: (run, onNavigate) => <OverviewView run={run} onNavigate={onNavigate} /> },
  { id: "listen", label: "Listen", render: (run) => <ListenView run={run} /> },
  { id: "downloads", label: "Downloads", render: (run) => <ExportsView run={run} /> },
  { id: "details", label: "Details", render: (run, onNavigate) => <DetailsView run={run} onNavigate={onNavigate} /> },
  { id: "findings", label: "Evidence", inDetails: true, render: (run) => <FindingsView run={run} /> },
  { id: "table", label: "Configurations", inDetails: true, render: (run) => <FullTableView run={run} /> },
  { id: "telephony", label: "Phone & VAD", inDetails: true, render: (run) => <TelephonyVadView run={run} /> },
  { id: "architecture", label: "Routing", inDetails: true, render: (run) => <ArchitectureView run={run} /> },
  { id: "cost", label: "Cost", inDetails: true, render: (run) => <CostView run={run} /> },
  { id: "readiness", label: "Readiness", inDetails: true, render: (run) => <ReadinessView run={run} /> },
];
