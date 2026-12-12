export function SectionHead({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <div className="mb-2 flex items-baseline justify-between gap-3">
      <h3 className="text-[15px] font-bold text-ink">{title}</h3>
      <p className="text-right text-[12px] text-muted">{subtitle}</p>
    </div>
  );
}
