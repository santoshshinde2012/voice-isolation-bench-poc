import "./result-views.css";

export function SectionHead({ title, subtitle, id, level = 3 }: {
  title: string;
  subtitle?: string;
  id?: string;
  level?: 3 | 4;
}) {
  const Heading = level === 3 ? "h3" : "h4";
  return (
    <header className="result-section-head">
      <Heading id={id} className={level === 3 ? "result-view-title" : undefined}>{title}</Heading>
      {subtitle && <p>{subtitle}</p>}
    </header>
  );
}
