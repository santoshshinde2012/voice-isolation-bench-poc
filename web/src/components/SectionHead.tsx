export function SectionHead({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <div className="mb-2 flex items-baseline justify-between gap-3">
      <h3 className="type-section">{title}</h3>
      <p className="text-right text-[12.5px] font-medium leading-snug text-muted">{subtitle}</p>
    </div>
  );
}
