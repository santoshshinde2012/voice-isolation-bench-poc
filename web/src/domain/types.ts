export type Tone = "good" | "bad" | "flat";
export type Level = "warn" | "info" | "ok";
export type Group = "recommended" | "raw" | "local" | "cloud" | "excluded";
export type PlayerRole = "raw" | "recommended" | "other";

export interface NamedChoice {
  id: string;
  label: string;
}

export interface PresetInfo {
  name: string;
  label: string;
  detail: string;
}

export type KrispMode = "live" | "published" | "cached" | "off";

export interface Catalog {
  presets: PresetInfo[];
  scenarios: NamedChoice[];
  compliance: NamedChoice[];
  networks: NamedChoice[];
  defaultNetwork: string;
  defaultMonthlyHours: number;
  voiceBudgetMs: number;
  maxRecordings?: number | null;
  krisp?: {
    status: "ready" | "key_required" | "offline" | "disabled";
    model: string | null;
  };
}

export interface RunSummary {
  id: string;
  headline: string;
  scenario: string;
  created: string;
  recommendedLabel: string;
  recommendedPlacement: string;
  score: number | null;
  fileCount: number;
}

export interface Finding {
  level: Level;
  code: string;
  title: string;
  text: string;
}

export interface Hero {
  label: string;
  placementLabel: string;
  meaning: string;
  score: number | null;
  meta: string;
}

export interface Kpi {
  label: string;
  value: string;
  unit: string;
  delta: string;
  tone: Tone;
}

export interface ScatterPoint {
  id: string;
  option: string;
  label: string;
  placement: string;
  placementLabel: string;
  group: Group;
  werPct: number | null;
  latencyMs: number | null;
  bystanderPerMin: number | null;
  falseBargeInsPerMin: number | null;
  score: number | null;
  rank: number | null;
  excludedReason: string | null;
  latencyChart: boolean;
  qualityChart: boolean;
}

export interface TableRow {
  rank: string;
  option: string;
  label: string;
  placement: string;
  placementLabel: string;
  group: Group;
  score: string;
  werPct: string;
  bystanderPerMin: string;
  falseBargeInsPerMin: string;
  falseTriggersPerMin: string;
  missPct: string;
  turnDelayMs: string;
  shortTurnDropPct: string;
  onsetLossDb: string;
  hallucPerMin: string;
  digitalSilencePct: string;
  rtf: string;
  latencyMs: string;
  excludedReason: string;
}

export interface DimCell {
  name: string;
  status: string;
  note: string;
}

export interface Scorecard {
  deployment: string;
  label: string;
  recommended: boolean;
  overall: string;
  dims: DimCell[];
}

export interface LatencyBar {
  label: string;
  algorithmicMs: number;
  computeP95Ms: number;
  networkP95Ms: number;
  totalP95Ms: number;
  verdict: string;
}

export interface LatencyDetail {
  label: string;
  algorithmicMs: string;
  computeP95Ms: string;
  networkP95Ms: string;
  totalP50Ms: string;
  totalP95Ms: string;
  share: string;
  verdict: string;
}

export interface CapacityRow {
  label: string;
  rtfP50: string;
  streamsPerCore: string;
  minutes: string;
  peakStreams: string;
  cores: string;
  usdPerMonth: string;
  basis: string;
}

export interface ComplianceCell {
  name: string;
  label: string;
  status: string;
  note: string;
}

export interface ComplianceRow {
  label: string;
  cells: ComplianceCell[];
}

export interface CostCard {
  label: string;
  value: string;
  unit: string;
  note: string;
}

export interface CostLine {
  name: string;
  kind: string;
  rtf: string;
  cores: string;
  usdPerMonth: string;
  note: string;
}

export interface CostViewModel {
  cards: CostCard[];
  rows: CostLine[];
  footnote: string;
}

export interface FlowStep {
  title: string;
  receives: string;
  emphasis: boolean;
}

export interface SettingItem {
  label: string;
  value: string;
}

export interface ArchitectureModel {
  steps: FlowStep[];
  settings: SettingItem[];
  notes: string[];
  downloads: string[];
}

export interface TokenView {
  tag: string;
  text: string;
}

export interface DiffView {
  label: string;
  configId: string;
  summary: string;
  tokens: TokenView[];
}

export interface PlayerView {
  option: string;
  label: string;
  url: string | null;
  recommended: boolean;
  role: PlayerRole;
}

export interface ListenFile {
  stem: string;
  file: string;
  players: PlayerView[];
  diffs: DiffView[];
}

export interface TelephonyRow {
  rank: string;
  label: string;
  placementLabel: string;
  score: string;
  werPct: string;
  falseBargeInsPerMin: string;
  bystanderPerMin: string;
  missPct: string;
  turnDelayMs: string;
}

export interface TelephonyViewModel {
  enabled: boolean;
  title: string;
  text: string;
  rows: TelephonyRow[];
}

export interface VadRow {
  label: string;
  threshold: string;
  missPct: string;
  falseBargeInsPerMin: string;
  cost: string;
  configured: string;
  best: string;
}

export interface VadViewModel {
  intro: string;
  rows: VadRow[];
}

export interface DownloadLink {
  name: string;
  url: string;
}

export interface FormState {
  budgetMs: number;
  scenario: string;
  telephony: boolean;
  monthlyHours: number;
  compliance: string[];
  network: string;
  transcripts: string;
  krisp: KrispMode;
}

export interface RunDocument {
  id: string;
  created: string;
  scenario: string;
  budgetMs: number | null;
  voiceBudgetMs: number;
  telephonyCheck: boolean;
  monthlyHours: number;
  fileCount: number;
  headline: string;
  reasons: string[];
  caveats: string[];
  findings: Finding[];
  insightPills: Finding[];
  hero: Hero | null;
  kpis: Kpi[];
  points: ScatterPoint[];
  rows: TableRow[];
  scorecards: Scorecard[];
  readinessHeadline: string;
  complianceNote: string;
  latencyBars: LatencyBar[];
  latencyDetail: LatencyDetail[];
  capacity: CapacityRow[];
  complianceRows: ComplianceRow[];
  assumptions: string[];
  sources: string[];
  costs: CostViewModel;
  architecture: ArchitectureModel | null;
  listen: ListenFile[];
  telephony: TelephonyViewModel;
  vad: VadViewModel;
  downloads: DownloadLink[];
  krisp?: { mode: "api" | "cache_only" | "published" | "not_included"; measured: boolean };
  form: Omit<FormState, "transcripts" | "krisp">;
}

export interface RunRequest {
  files: File[];
  form: FormState;
}
