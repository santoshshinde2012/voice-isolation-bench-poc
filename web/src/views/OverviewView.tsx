import { InsightPills } from "../components/InsightPills";
import { KpiCard } from "../components/KpiCard";
import { ScorecardTable } from "../components/ScorecardTable";
import { ScoreGauge } from "../components/ScoreGauge";
import { SectionHead } from "../components/SectionHead";
import { TradeoffCharts } from "../charts/TradeoffCharts";
import type { RunDocument } from "../domain/types";

export function OverviewView({ run }: { run: RunDocument }) {
  const hero = run.hero;
  return (
    <div className="flex flex-col gap-3">
      <section className="rounded-xl border border-line bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        {hero ? (
          <>
            <div className="flex items-center justify-between gap-4">
              <div className="min-w-0">
                <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-navy">
                  Recommended configuration
                </p>
                <div className="mt-1 flex flex-wrap items-center gap-2">
                  <h2 className="text-[26px] font-bold leading-none tracking-tight text-ink">{hero.label}</h2>
                  <span className="rounded-full border border-[#BFDBFE] bg-[#EFF6FF] px-2.5 py-1 text-[12px] font-semibold text-navy">
                    {hero.placementLabel}
                  </span>
                </div>
                <p className="mt-1.5 max-w-[640px] text-[13px] leading-snug text-body">{hero.meaning}</p>
              </div>
              <ScoreGauge score={hero.score} />
            </div>
            <div className="mt-3 grid grid-cols-4 gap-2.5">
              {run.kpis.map((kpi) => (
                <KpiCard key={kpi.label} {...kpi} />
              ))}
            </div>
            <div className="mt-3">
              <InsightPills pills={run.insightPills} />
            </div>
            <p className="mt-3 border-t border-[#F1F5F9] pt-2 text-[12px] text-muted">{hero.meta}</p>
          </>
        ) : (
          <div>
            <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-navy">No recommendation</p>
            <h2 className="mt-1 text-[20px] font-bold text-ink">{run.headline}</h2>
          </div>
        )}
      </section>
      <TradeoffCharts points={run.points} voiceBudgetMs={run.voiceBudgetMs} />
      {run.scorecards.length ? (
        <section className="rounded-xl border border-line bg-white px-3 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <SectionHead title="Enterprise readiness" subtitle={run.complianceNote} />
          <p className="mb-2 text-[13px] leading-snug text-body">{run.readinessHeadline}</p>
          <ScorecardTable cards={run.scorecards} />
        </section>
      ) : null}
    </div>
  );
}
