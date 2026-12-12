import "./result-views.css";

const STATUS: Record<string, { tone: string; label: string }> = {
  pass: { tone: "pass", label: "Pass" },
  conditional: { tone: "warn", label: "Conditional" },
  fail: { tone: "fail", label: "Fail" },
  "not measured": { tone: "neutral", label: "Not measured" },
};

export function StatusBadge({ status, title }: { status: string; title?: string }) {
  const item = STATUS[status.trim().toLowerCase()];
  return (
    <span title={title} className="result-indicator" data-tone={item?.tone}>
      {item?.label ?? (status || "Not measured")}
    </span>
  );
}
