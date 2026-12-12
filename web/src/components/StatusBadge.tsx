const STYLE: Record<string, string> = {
  pass: "bg-[#DCFCE7] text-[#166534]",
  conditional: "bg-[#FEF3C7] text-[#92400E]",
  fail: "bg-[#FEE2E2] text-[#991B1B]",
  "not measured": "bg-[#F1F5F9] text-[#475569]",
};

const LABEL: Record<string, string> = {
  pass: "Pass",
  conditional: "Conditional",
  fail: "Fail",
  "not measured": "Not measured",
};

export function StatusBadge({ status, title }: { status: string; title?: string }) {
  const key = status.trim().toLowerCase();
  const tone = STYLE[key] ?? "bg-[#F1F5F9] text-[#475569]";
  return (
    <span
      title={title}
      className={`inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold ${tone}`}
    >
      {LABEL[key] ?? status}
    </span>
  );
}
